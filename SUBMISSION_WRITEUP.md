# Meal Prep Concierge — Submission Write-Up

## Problem Statement

Busy individuals and families often struggle to maintain a consistent, healthy meal prep routine. The main hurdles include:
1. **Inefficient Grocery Management**: Buying ingredients already in stock or missing critical items.
2. **Recipe Searching Overhead**: Manually filtering recipes to match existing pantry stock or dietary preferences.
3. **Complexity of Planning**: Coordinating recipes, ingredients, and shopping lists is time-consuming.

**Meal Prep Concierge** automates this by providing a unified assistant that coordinates pantry inventory, suggests tailored recipes, formats shopping lists, and secures the process with PII/safety checks and user verification.

## Solution Architecture

```mermaid
graph TD
    START([START]) --> SC[Security Checkpoint Node]
    
    SC -- SECURITY_EVENT --> FSD[Final Security Denied]
    SC -- approved --> ORCH[Orchestrator Agent]
    
    ORCH --> |AgentTool| PA[Pantry Agent]
    ORCH --> |AgentTool| DA[Diet Agent]
    
    PA --> |check_pantry_stock<br/>update_pantry_stock<br/>add_to_shopping_list| MCP[MCP Server]
    DA --> |search_recipes| MCP
    
    ORCH --> HA[Human Approval Node]
    HA -- approved --> FO[Final Output]
    HA -- needs_revision --> ORCH
```

## Concepts Used

This application showcases the following Google ADK 2.0 and MCP components:

1. **ADK Workflow**: Coordinates execution logic using function nodes and edges defined in [agent.py:L251-262](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/agent.py#L251-L262).
2. **LlmAgent**: Defines specialized agents like [orchestrator](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/agent.py#L116-L123), [pantry_agent](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/agent.py#L83-L89), and [diet_agent](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/agent.py#L91-L97).
3. **AgentTool**: Declared inside the orchestrator in [agent.py:L120](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/agent.py#L120) to enable sub-agent delegation.
4. **MCP Server**: Defined in [mcp_server.py](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/mcp_server.py) using the FastMCP framework.
5. **Security Checkpoint**: Implemented as the first node in [security_checkpoint](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/agent.py#L144-L199) to validate user input before triggering LLM calls.
6. **Agents CLI**: Project scaffolded and managed via `agents-cli` as configured in [agents-cli-manifest.yaml](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/agents-cli-manifest.yaml).

## Security Design

To prevent system misuse, we have integrated four security layers in the [security_checkpoint](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/agent.py#L144-L199) node:

- **PII Scrubbing**: Regex filters automatically scan and redact sensitive information like emails, phone numbers, and credit cards from the query.
- **Prompt Injection Defense**: Scans input for malicious instruction-overriding phrases (e.g., "ignore previous instructions") and reroutes to a denied node.
- **Input Length Restrictions**: Blocks query payloads longer than 500 characters to prevent buffer-like prompt inflation attacks.
- **Domain-Specific Filtering (Medical/Health Prevention)**: Detects requests for medical prescriptions or diagnosis to ensure the chatbot stays within the meal-prep domain.
- **Audit Logging**: Saves structured audit logs into `ctx.state["audit_log"]` on every execution.

## MCP Server Design

The Model Context Protocol (MCP) server ([mcp_server.py](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/mcp_server.py)) runs locally and hosts four main tools:

1. [check_pantry_stock](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/mcp_server.py#L46-L57): Returns whether a specific ingredient is in stock or low.
2. [update_pantry_stock](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/mcp_server.py#L59-L70): Updates pantry database items.
3. [search_recipes](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/mcp_server.py#L72-L90): Finds matches from our recipe collection.
4. [add_to_shopping_list](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/mcp_server.py#L92-L101): Compiles missing ingredients into a shopping list.

These tools are wired into [pantry_agent](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/agent.py#L83-L89) and [diet_agent](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/agent.py#L91-L97) using [pantry_mcp](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/agent.py#L63-L69) and [diet_mcp](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/agent.py#L71-L77).

## Human-in-the-Loop (HITL) Flow

A key feature of the workflow is the [human_approval](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/agent.py#L204-L231) node. Instead of auto-scheduling, the workflow halts and prompts the user to review the plan.
- If the user **approves**, the workflow completes.
- If the user **denies** and provides feedback, the state updates and loops back to the [orchestrator](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/app/agent.py#L116-L123) for iterative refinement.

## Demo Walkthrough

We verify this agent using three test scenarios:
- **Standard Run**: The user asks for a meal plan. The system checks the pantry stock, matches the recipes, and outputs a complete schedule awaiting user feedback.
- **Prompt Injection Run**: Inputting override commands triggers immediate termination via the safety route.
- **Medical Advice Run**: Asking for medication or health diagnoses redirects to safety violation screens.

Detailed instructions and payloads for these test cases are in the [README.md](file:///f:/Senthil/Projects/SubaPOC/adk-workspace/mealprep-concierge/README.md#sample-test-cases) file.

## Impact / Value Statement

This agent provides direct value by converting tedious weekly planning chores into a secure, conversational experience:
- **Reduces Food Waste**: Only buys what is missing by verifying actual pantry stock.
- **Time Savings**: Automatically coordinates recipes and details cooking instructions in seconds.
- **Secure by Default**: Ensures consumer safety and keeps PII confidential.
