# Browser LLM Proxy Launcher

Tabbed launcher for browser-backed OpenAI-compatible proxy projects:

- Qwen free browser proxy on `http://127.0.0.1:3264/api`
- Z.AI free browser proxy on `http://127.0.0.1:3266/api`
- DeepSeek free browser proxy on `http://127.0.0.1:9655`
- Hermes Agent configuration using the existing `E:\agent coding\hermes-agent` install

Each tab can:

- clone or pull the proxy Git repository into `bundled_projects`
- run `npm install`
- run the proxy auth script
- start and stop the proxy
- check the port owner
- call `/health`
- send a simple chat test
- send a tool-call test

The Hermes tab can:

- write a known-good `.hermes-home/config.yaml` with Qwen, Z.AI, and DeepSeek custom providers
- choose the default Hermes provider/model
- run `HERMES_DOCTOR.ps1`
- run a short `LAUNCH_HERMES.ps1 --ignore-rules -z ...` smoke test
- open the Hermes config and install folder

These proxies use normal/free web chat sessions through a browser. They are slower and more fragile than official APIs, and the saved browser sessions must stay local.
