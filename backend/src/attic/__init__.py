"""attic: local home archive."""

import os

# LangGraph pulls in LangSmith, which uploads traces when these are on. Nothing may
# leave the machine, so they are forced off before anything imports LangGraph.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
