"""Local TLS Steam fixture used only by restore-drill containers."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import ssl
import time
from urllib.parse import urlsplit

ROOT = Path("/drill-state")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = urlsplit(self.path).path
        if "GetOwnedGames" in path:
            if not (ROOT / "release-provider").exists():
                (ROOT / "provider-request").write_text("received")
                time.sleep(40)
            data = {
                "response": {
                    "game_count": 1,
                    "games": [
                        {
                            "appid": 730,
                            "name": "Synthetic Restore Choice",
                            "playtime_forever": 60,
                        }
                    ],
                }
            }
        elif "GetPlayerSummaries" in path:
            data = {
                "response": {
                    "players": [
                        {
                            "steamid": "101",
                            "personaname": "Synthetic",
                            "avatarfull": "",
                            "profileurl": "",
                        }
                    ]
                }
            }
        elif "GetRecentlyPlayedGames" in path:
            data = {"response": {"total_count": 0, "games": []}}
        elif "GetPlayerAchievements" in path:
            data = {
                "playerstats": {"steamID": "101", "success": True, "achievements": []}
            }
        elif "GetGlobalAchievement" in path:
            data = {"achievementpercentages": {"achievements": []}}
        else:
            self.send_error(404)
            return
        payload = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass


server = ThreadingHTTPServer(("0.0.0.0", 9100), Handler)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(ROOT / "provider-cert.pem", ROOT / "provider-key.pem")
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
