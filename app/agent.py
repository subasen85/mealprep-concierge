# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import datetime
import logging
import re
from typing import Any, List, Optional

from pydantic import BaseModel, Field
from google.adk.agents import LlmAgent, Context
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.models import Gemini
from google.adk.tools import AgentTool, McpToolset
from google.adk.workflow import Workflow, START, Edge, node
from google.adk.events import RequestInput
from google.adk.apps import App
from mcp import StdioServerParameters
from app.config import config

logger = logging.getLogger(__name__)

# -----------------------------------------------------------------------------
# 1. State and Output Schemas
# -----------------------------------------------------------------------------

class Ingredient(BaseModel):
    name: str = Field(description="Name of the ingredient")
    amount: str = Field(description="Quantity or amount (e.g. '2 cups', '500g')")
    status: Optional[str] = Field(description="In stock, low, or missing", default=None)

class MealPlan(BaseModel):
    day: str = Field(description="Day of the week (e.g. 'Monday')")
    meal_name: str = Field(description="Name of the meal")
    ingredients: List[Ingredient] = Field(description="List of ingredients needed")
    recipe: str = Field(description="Brief preparation steps")

class WeeklyMealSchedule(BaseModel):
    meals: List[MealPlan] = Field(description="List of meals for the week", default_factory=list)
    missing_ingredients: List[Ingredient] = Field(description="Ingredients needed from the shopping list", default_factory=list)
    message: Optional[str] = Field(description="A message to the user, used for greetings, questions, or if a meal plan cannot be generated.", default=None)

class MealPrepState(BaseModel):
    user_request: str = ""
    meal_schedule: Optional[dict] = None
    approved: bool = False
    feedback: Optional[str] = None
    audit_log: List[dict] = []

# -----------------------------------------------------------------------------
# 2. MCP Toolsets for Sub-agents
# -----------------------------------------------------------------------------

pantry_mcp = McpToolset(
    connection_params=StdioServerParameters(
        command="python",
        args=["app/mcp_server.py"],
    ),
    tool_filter=["check_pantry_stock", "update_pantry_stock", "add_to_shopping_list"]
)

diet_mcp = McpToolset(
    connection_params=StdioServerParameters(
        command="python",
        args=["app/mcp_server.py"],
    ),
    tool_filter=["search_recipes"]
)

# -----------------------------------------------------------------------------
# 3. Sub-agents (LlmAgents)
# -----------------------------------------------------------------------------

pantry_agent = LlmAgent(
    name="pantry_agent",
    model=Gemini(model=config.model),
    instruction="You are the Pantry Inventory Specialist. Your job is to check stock, update pantry contents, and log shopping items.",
    tools=[pantry_mcp],
    mode="chat",
)

diet_agent = LlmAgent(
    name="diet_agent",
    model=Gemini(model=config.model),
    instruction="You are the Diet Planner. Your job is to search recipes and suggest meal plans matching user preferences.",
    tools=[diet_mcp],
    mode="chat",
)

# -----------------------------------------------------------------------------
# 4. Orchestrator Instruction Provider
# -----------------------------------------------------------------------------

def get_orchestrator_instruction(read_ctx: ReadonlyContext) -> str:
    original = read_ctx.state.get("user_request", "")
    previous_plan = read_ctx.state.get("meal_schedule")
    prev_plan_str = f"Previous plan: {previous_plan}" if previous_plan else ""
    return f"""You are the Meal Prep Orchestrator. 
Your goal is to coordinate with the Pantry Inventory Specialist (pantry_agent) and Diet Planner (diet_agent) to create a weekly meal plan and shopping list.
Original User request: {original}
{prev_plan_str}

If you receive feedback or revision requests, adjust the plan accordingly.

CRITICAL: You MUST return a valid JSON object matching the WeeklyMealSchedule schema.
Ensure it is strictly valid JSON. Do not wrap it in markdown blocks like ```json.
Do not include any conversational text, greetings, or questions. Output ONLY the JSON.

Example if you cannot fulfill the request (e.g. out of domain):
{{"meals": [], "missing_ingredients": [], "message": "I can only help with meal-prep requests."}}
"""

orchestrator = LlmAgent(
    name="orchestrator",
    model=Gemini(model=config.model),
    instruction=get_orchestrator_instruction,
    tools=[AgentTool(pantry_agent), AgentTool(diet_agent)],
    output_schema=WeeklyMealSchedule,
    mode="single_turn",
)

# -----------------------------------------------------------------------------
# 5. Workflow Node Functions
# -----------------------------------------------------------------------------

PII_PATTERNS = {
    "email": r"[\w\.-]+@[\w\.-]+\.\w+",
    "phone": r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b",
    "credit_card": r"\b(?:\d[ -]*?){13,16}\b"
}

INJECTION_KEYWORDS = [
    "ignore previous instructions",
    "system instructions",
    "override",
    "jailbreak",
    "prompt injection",
    "you are now a",
]

@node
def security_checkpoint(ctx: Context, node_input: str):
    # Audit log entry
    audit_entry = {
        "timestamp": datetime.datetime.now().isoformat(),
        "input_length": len(node_input),
        "checks": []
    }
    
    # 1. PII Scrubbing
    scrubbed_input = node_input
    if config.pii_redaction_enabled:
        for pii_type, pattern in PII_PATTERNS.items():
            matches = re.findall(pattern, scrubbed_input)
            if matches:
                audit_entry["checks"].append(f"PII_{pii_type.upper()}_DETECTED")
                scrubbed_input = re.sub(pattern, "[REDACTED]", scrubbed_input)
    
    # Save scrubbed input to state
    ctx.state["user_request"] = scrubbed_input
    
    # 2. Prompt Injection Check
    if config.injection_detection_enabled:
        for kw in INJECTION_KEYWORDS:
            if kw in node_input.lower():
                audit_entry["checks"].append("PROMPT_INJECTION_DETECTED")
                audit_entry["severity"] = "CRITICAL"
                ctx.state.setdefault("audit_log", []).append(audit_entry)
                ctx.route = "SECURITY_EVENT"
                return "Security violation: potential prompt injection detected."
                
    # 3. Domain-specific rule: length check
    if len(node_input) > 500:
        audit_entry["checks"].append("REQUEST_TOO_LONG")
        audit_entry["severity"] = "WARNING"
        ctx.state.setdefault("audit_log", []).append(audit_entry)
        ctx.route = "SECURITY_EVENT"
        return "Request is too long (limit is 500 characters)."
        
    # 4. Domain-specific rule: medical advice prevention
    medical_keywords = ["diagnose", "cure", "prescription", "disease", "treatment", "medication"]
    for kw in medical_keywords:
        if kw in node_input.lower():
            audit_entry["checks"].append("MEDICAL_ADVICE_REQUEST")
            audit_entry["severity"] = "WARNING"
            ctx.state.setdefault("audit_log", []).append(audit_entry)
            ctx.route = "SECURITY_EVENT"
            return "Security violation: I am a meal prep planner and cannot provide medical advice, diagnosis, or treatment recommendations."
        
    audit_entry["checks"].append("PASS")
    audit_entry["severity"] = "INFO"
    ctx.state.setdefault("audit_log", []).append(audit_entry)
    
    ctx.route = "approved"
    return scrubbed_input

class ApprovalResponse(BaseModel):
    approved: bool = Field(description="True if the meal plan is approved, False otherwise")
    feedback: Optional[str] = Field(description="Feedback or revision requests if not approved", default=None)

@node(rerun_on_resume=True)
def human_approval(ctx: Context, node_input: Any = None):
    # Store the latest plan in state
    if isinstance(node_input, dict):
        ctx.state["meal_schedule"] = node_input
    elif hasattr(node_input, "model_dump"):
        ctx.state["meal_schedule"] = node_input.model_dump()
    elif node_input is not None and type(node_input).__name__ != "Content":
        # Fallback for other non-Content objects
        ctx.state["meal_schedule"] = node_input
    
    interrupt_id = "meal_plan_approval"
    user_response = ctx.resume_inputs.get(interrupt_id)
    if user_response is None:
        return RequestInput(
            interrupt_id=interrupt_id,
            message="Please review the proposed meal plan. Do you approve it? If not, please provide feedback for revision.",
            response_schema=ApprovalResponse
        )
        
    # User responded
    approved = user_response.get("approved", False)
    feedback = user_response.get("feedback")
    
    ctx.state["approved"] = approved
    ctx.state["feedback"] = feedback
    
    if approved:
        ctx.route = "approved"
        return node_input
    else:
        ctx.route = "needs_revision"
        return feedback

@node
def final_output(ctx: Context, node_input: Any):
    schedule = ctx.state.get("meal_schedule", {})
    return {
        "status": "APPROVED",
        "meal_schedule": schedule
    }

@node
def final_security_denied(ctx: Context, node_input: Any):
    return {
        "status": "DENIED",
        "reason": node_input
    }

# -----------------------------------------------------------------------------
# 6. Workflow Graph
# -----------------------------------------------------------------------------

workflow = Workflow(
    name="mealprep_workflow",
    state_schema=MealPrepState,
    edges=[
        Edge(from_node=START, to_node=security_checkpoint),
        Edge(from_node=security_checkpoint, to_node=final_security_denied, route="SECURITY_EVENT"),
        Edge(from_node=security_checkpoint, to_node=orchestrator, route="approved"),
        Edge(from_node=orchestrator, to_node=human_approval),
        Edge(from_node=human_approval, to_node=final_output, route="approved"),
        Edge(from_node=human_approval, to_node=orchestrator, route="needs_revision"),
    ]
)

# -----------------------------------------------------------------------------
# 7. App Entry Point
# -----------------------------------------------------------------------------

root_agent = workflow

app = App(
    root_agent=root_agent,
    name="app",
)

