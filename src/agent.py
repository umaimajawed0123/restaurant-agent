"""The Pydantic AI restaurant agent: knowledge search plus order, booking and complaint tools."""

from pydantic_ai import Agent, RunContext

from src.dependencies import AgentDependencies
from src.prompts import MAIN_SYSTEM_PROMPT
from src.providers import get_llm_model
from src.restaurant import book_table, now, place_order, record_complaint
from src.settings import Settings
from src.tools import SearchType, format_results_for_llm, search_documents


def create_agent(settings: Settings) -> Agent[AgentDependencies, str]:
    """Build the restaurant agent."""
    agent = Agent(
        get_llm_model(settings),
        deps_type=AgentDependencies,
        instructions=MAIN_SYSTEM_PROMPT,
    )
    agent.instructions(current_time)
    agent.tool(search_knowledge_base)
    agent.tool(place_order)
    agent.tool_plain(book_table)
    agent.tool_plain(record_complaint)
    return agent


def current_time() -> str:
    """Tell the model today's date so it understands words like 'tomorrow'."""
    return f"Current Pakistan date and time: {now():%A %Y-%m-%d %H:%M}."


async def search_knowledge_base(
    ctx: RunContext[AgentDependencies],
    query: str,
    match_count: int = 5,
    search_type: SearchType = "hybrid",
) -> str:
    """Search the restaurant knowledge base.

    Args:
        ctx: Run context; `ctx.deps` holds the embedder and vector store.
        query: A focused search query.
        match_count: How many passages to return (1-15).
        search_type: "hybrid" (default), "fallback", "keyword" or "semantic".
    """
    results = await search_documents(ctx.deps, query, match_count, search_type)
    return format_results_for_llm(results)
