"""Lights, plugs and scenes through Home Assistant."""

import re

import requests

from modules.plugin_manager import Param, PluginBase, Tool, ToolError

SWITCHABLE = ("light", "switch", "fan", "media_player", "input_boolean", "climate", "humidifier")
# These can let somebody in or do harm, so they are left out: lock, cover, alarm_control_panel


class HomeAssistantPlugin(PluginBase):
    name = "Home Assistant"
    version = "2.0.0"
    description = "Switches lights, plugs and scenes at home"

    def initialize(self) -> bool:
        self.url = str(self.config.get("url") or "").rstrip("/")
        if not self.url.startswith(("http://", "https://")) or not self.config.get("token"):
            self.reason = "Missing in the settings: plugins.home_assistant.url and token"
            return False
        return True

    def tools(self):
        device = {"device": Param("name, for example desk lamp")}
        return [
            Tool("list_devices", "Shows the devices at home and whether they are on", self.list),
            Tool("turn_on_device", "Switches a device at home on", lambda device: self.switch(device, "turn_on"), device),
            Tool("turn_off_device", "Switches a device at home off", lambda device: self.switch(device, "turn_off"), device),
            Tool("start_scene", "Starts a scene at home", lambda scene: self.switch(scene, "turn_on", ("scene",)),
                 {"scene": Param("name, for example movie night")}),
        ]

    def _ask(self, method: str, path: str, body=None):
        try:
            answer = requests.request(method, self.url + path, json=body, timeout=15, allow_redirects=False,
                                      headers={"Authorization": f"Bearer {self.config['token']}"})
            if answer.status_code == 401:
                raise ToolError("Home Assistant does not accept the token")
            answer.raise_for_status()
            return answer.json()
        except ValueError:
            raise ToolError("Home Assistant sent an unreadable answer") from None
        except requests.RequestException:
            raise ToolError("Home Assistant cannot be reached") from None

    def _devices(self, kinds):
        return [{"id": s["entity_id"], "name": s.get("attributes", {}).get("friendly_name") or s["entity_id"], "state": s["state"]}
                for s in self._ask("GET", "/api/states") if s["entity_id"].split(".")[0] in kinds]

    def list(self) -> str:
        return "\n".join(f"{d['name']}: {d['state']}" for d in self._devices(SWITCHABLE)) or "There are no devices"

    def switch(self, name: str, action: str, kinds=SWITCHABLE) -> str:
        wanted = re.sub(r"[\W_]+", " ", name.lower()).strip()
        devices = self._devices(kinds)
        exact = [d for d in devices if wanted in (re.sub(r"[\W_]+", " ", d["name"].lower()).strip(), d["id"].lower())]
        found = exact or [d for d in devices if wanted and wanted in d["name"].lower()]
        if not found:
            raise ToolError(f"There is no {name} at home")
        if len(found) > 1:
            raise ToolError("Which one? " + ", ".join(d["name"] for d in found[:10]))
        self._ask("POST", f"/api/services/{found[0]['id'].split('.')[0]}/{action}", {"entity_id": found[0]["id"]})
        return f"{found[0]['name']} is {'on' if action == 'turn_on' else 'off'}"
