# Browser LLM Proxy Launcher

Tabbed launcher for browser-backed OpenAI-compatible proxy projects:

- Qwen free browser proxy on `http://127.0.0.1:3264/api`
- Z.AI free browser proxy on `http://127.0.0.1:3266/api`
- DeepSeek free browser proxy on `http://127.0.0.1:9655`

Each tab can:

- clone or pull the proxy Git repository into `bundled_projects`
- run `npm install`
- run the proxy auth script
- start and stop the proxy
- check the port owner
- call `/health`
- send a simple chat test
- send a tool-call test

These proxies use normal/free web chat sessions through a browser. They are slower and more fragile than official APIs, and the saved browser sessions must stay local.
