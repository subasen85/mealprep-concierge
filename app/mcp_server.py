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

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("MealPrep MCP Server")

# Local database for pantry
pantry_db = {
    "chicken breast": {"amount": "500g", "status": "in_stock"},
    "brown rice": {"amount": "1kg", "status": "in_stock"},
    "fresh broccoli": {"amount": "2 heads", "status": "in_stock"},
    "olive oil": {"amount": "1 bottle", "status": "in_stock"},
    "greek yogurt": {"amount": "100g", "status": "low"},
}

# Local database for recipes
recipes_db = {
    "lemon herb grilled chicken": {
        "ingredients": ["chicken breast", "olive oil", "lemon juice", "oregano"],
        "steps": "Marinate chicken in lemon juice, olive oil, and herbs. Grill for 6-8 minutes per side."
    },
    "garlic broccoli rice": {
        "ingredients": ["brown rice", "fresh broccoli", "garlic", "olive oil"],
        "steps": "Boil brown rice. Saute minced garlic and chopped broccoli in olive oil. Mix with rice."
    },
    "yogurt parfait": {
        "ingredients": ["greek yogurt", "honey", "mixed berries", "granola"],
        "steps": "Layer yogurt, berries, granola, and honey in a glass. Serve chilled."
    }
}

shopping_list = []

@mcp.tool()
def check_pantry_stock(item_name: str) -> str:
    """Check if an ingredient is available in the pantry.
    
    Args:
        item_name: The name of the ingredient.
    """
    name = item_name.lower()
    for key, data in pantry_db.items():
        if key in name or name in key:
            return f"Found '{key}' in pantry: {data['amount']} ({data['status']})"
    return f"'{item_name}' is missing from pantry"

@mcp.tool()
def update_pantry_stock(item_name: str, quantity: str, status: str) -> str:
    """Update the quantity and status of an ingredient in the pantry.
    
    Args:
        item_name: Name of the ingredient.
        quantity: Quantity/amount (e.g. '3 cups', '200g').
        status: Status (e.g. 'in_stock', 'low', 'missing').
    """
    name = item_name.lower()
    pantry_db[name] = {"amount": quantity, "status": status}
    return f"Updated '{item_name}' in pantry to {quantity} ({status})"

@mcp.tool()
def search_recipes(query: str) -> str:
    """Search for recipes by ingredient name or meal type.
    
    Args:
        query: Search term (e.g. 'chicken', 'rice').
    """
    term = query.lower()
    matches = []
    for name, data in recipes_db.items():
        if term in name or any(term in ing for ing in data["ingredients"]):
            matches.append(
                f"- {name.title()}:\n"
                f"  Ingredients: {', '.join(data['ingredients'])}\n"
                f"  Steps: {data['steps']}"
            )
    if matches:
        return "\n".join(matches)
    return f"No recipes found for query: '{query}'"

@mcp.tool()
def add_to_shopping_list(item_name: str, quantity: str) -> str:
    """Add a missing ingredient and quantity to the shopping list.
    
    Args:
        item_name: Name of the item.
        quantity: Required quantity.
    """
    shopping_list.append({"item": item_name, "quantity": quantity})
    return f"Added '{item_name}' ({quantity}) to the shopping list"

if __name__ == "__main__":
    mcp.run(transport="stdio")
