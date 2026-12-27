"""Opens a page in a certain browser."""

from modules.plugin_manager import Param, PluginBase, Tool, ToolError


class BrowserPlugin(PluginBase):
    name = "Browser"
    version = "2.0.0"
    description = "Opens pages in Chrome, Firefox or Edge instead of the default browser"

    BROWSERS = {
        "linux": {"chrome": ["google-chrome-stable", "google-chrome", "chromium"], "firefox": ["firefox"],
                  "edge": ["microsoft-edge-stable", "microsoft-edge"]},
        "windows": {"chrome": ["chrome"], "firefox": ["firefox"], "edge": ["msedge"]},
        "darwin": {"chrome": ["Google Chrome"], "firefox": ["Firefox"], "edge": ["Microsoft Edge"]},
    }

    def tools(self):
        return [Tool("open_url_in", "Opens a web page in chrome, firefox or edge", self.open_in,
                     {"url": Param("http or https address"), "browser": Param("chrome, firefox or edge")}, confirm=True,
                     summary=lambda a: f"Open {a['url'][:300]} in {a['browser']}?")]

    def open_in(self, url: str, browser: str) -> str:
        system = self.assistant.system
        url = system.web_address(url)
        names = self.BROWSERS.get(system.system, {}).get(browser.lower())
        if not names:
            raise ToolError(f"{browser} is not a browser I know")
        if system.system == "darwin":
            system.run(["open", "-a", names[0], url])
            return f"Opened {url} in {browser}"
        for name in names:
            path = system.which(name)
            if path:
                system.launch([path, url])
                return f"Opened {url} in {browser}"
        raise ToolError(f"{browser} is not installed")
