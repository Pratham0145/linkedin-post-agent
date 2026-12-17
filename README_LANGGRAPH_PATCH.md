# LangGraph research-agent patch

This patch adds a topic-led research agent while retaining the existing Groq client,
writer, image generator, pacing, queue format, and manual-review workflow.

## Files
- `src/research_agent.py` — LangGraph state machine with `search_web` and `read_webpage` tools.
- `src/pipeline.py` — adds `--topic` and sends the research agent's collected sources to the existing writer.
- `requirements.txt` — add `langgraph>=1.0,<2.0` to your existing dependencies.

## Setup
1. Back up your existing `src/pipeline.py`.
2. Copy the two `src/` files from this patch into your project's `src/` folder.
3. Install LangGraph:
   `pip install "langgraph>=1.0,<2.0"`
4. Add a Tavily API key to `.env`:
   `TAVILY_API_KEY=your_tavily_key`
5. Optional: limit searches to specific websites by adding comma-separated domains:
   `RESEARCH_ALLOWED_DOMAINS=openai.com,anthropic.com,deepmind.google,github.com`
6. Optional limits:
   `RESEARCH_MAX_ACTIONS=7`
   `RESEARCH_MAX_SOURCES=4`

## Run
`python -m src.pipeline --topic "OpenAI Skydive: Jarvis-like voice AI assistant"`

The agent chooses when to search and which result pages to read. It retries after a failed page
by returning to its planning node. It gathers up to four pages and passes their extracted text
and source URLs to the existing writer. The pipeline saves a draft and image; it does not publish.

## Notes
- Existing `GROQ_API_KEY_1...N`, model, key rotation, and `src.llm.ask_json` are reused.
- Tavily is called directly over HTTPS; no `langchain-tavily` integration is required.
- `RESEARCH_ALLOWED_DOMAINS` restricts search results to those domains when set. Leave it unset
  to search the broader web.
- This patch was syntax-checked locally. Live Tavily/Groq execution requires your local API keys
  and has not been run in this environment.
