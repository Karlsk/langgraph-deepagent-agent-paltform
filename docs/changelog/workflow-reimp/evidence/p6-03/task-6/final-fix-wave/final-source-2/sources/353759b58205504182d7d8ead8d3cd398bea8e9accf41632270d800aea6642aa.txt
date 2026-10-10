"""DuckDuckGo search tool for LangGraph.

This module provides a DuckDuckGo search tool that can be used with LangGraph
to perform web searches. It returns up to 10 search results and handles errors
gracefully.
"""

from langchain_community.tools import DuckDuckGoSearchResults

from app.core.langgraph.builtin_tool_names import DUCKDUCKGO_SEARCH_NAME

duckduckgo_search_tool = DuckDuckGoSearchResults(name=DUCKDUCKGO_SEARCH_NAME, num_results=10, handle_tool_error=True)
