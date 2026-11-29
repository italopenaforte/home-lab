#!/usr/bin/env python3
"""Copia do Emby para o Jellyfin o que já foi assistido e o que está em andamento.

Os dois servidores montam a mesma biblioteca em /media, então cada item é casado
pelo caminho idêntico do arquivo. Sem --apply nada é gravado. O Emby só é lido.

    EMBY_API_KEY=... JELLYFIN_API_KEY=... scripts/import-emby-watched.py [--apply]
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

WATCHED = "visto"
POSITION = "posição"
UNMATCHED = "sem correspondência"
UP_TO_DATE = "já está igual"
ITEM_QUERY = {"Recursive": "true", "IncludeItemTypes": "Movie,Episode", "Fields": "Path"}


class Rejected(Exception):
    """The server refused the API key."""


class Server:
    def __init__(self, name, base_url, headers, opener=urllib.request.urlopen):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.headers = headers
        self.opener = opener

    def request(self, method, path, params=None, body=None):
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = None if body is None else json.dumps(body).encode()
        headers = dict(self.headers, Accept="application/json")
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self.opener(req, timeout=60) as response:
                raw = response.read()
        except urllib.error.HTTPError as error:
            if error.code == 401:
                error.close()
                raise Rejected(self.name) from None
            raise
        return json.loads(raw) if raw else None

    def get(self, path, **params):
        return self.request("GET", path, params)


def find_user(users, wanted, server):
    if wanted:
        matches = [u for u in users if u["Name"].lower() == wanted.lower()]
    else:
        matches = users if len(users) == 1 else []
    if len(matches) != 1:
        names = ", ".join(sorted(u["Name"] for u in users))
        sys.exit(f"Erro: indique o usuário do {server} (existentes: {names}).")
    return matches[0]


def plan_actions(emby_items, jellyfin_by_path):
    """Decide, for each Emby item with playback state, what Jellyfin must receive."""
    actions = []
    for item in emby_items:
        state = item.get("UserData") or {}
        played = bool(state.get("Played"))
        ticks = state.get("PlaybackPositionTicks") or 0
        if not played and ticks <= 0:
            continue
        target = jellyfin_by_path.get(item.get("Path"))
        if target is None:
            actions.append((UNMATCHED, item, None, None))
            continue
        current = target.get("UserData") or {}
        if played:
            if current.get("Played"):
                actions.append((UP_TO_DATE, item, target, None))
                continue
            update = {"Played": True, "PlayCount": max(state.get("PlayCount") or 0, 1)}
            decision = WATCHED
        else:
            if current.get("Played") or (current.get("PlaybackPositionTicks") or 0) == ticks:
                actions.append((UP_TO_DATE, item, target, None))
                continue
            update = {"Played": False, "PlaybackPositionTicks": ticks}
            decision = POSITION
        if state.get("LastPlayedDate"):
            update["LastPlayedDate"] = state["LastPlayedDate"]
        actions.append((decision, item, target, update))
    return actions


def run(emby, jellyfin, emby_user_name, jellyfin_user_name, apply, out=sys.stdout):
    emby_user = find_user(emby.get("/emby/Users"), emby_user_name, "Emby")
    jellyfin_user = find_user(jellyfin.get("/Users"), jellyfin_user_name or emby_user["Name"], "Jellyfin")
    emby_items = emby.get(f"/emby/Users/{emby_user['Id']}/Items", **ITEM_QUERY)["Items"]
    jellyfin_items = jellyfin.get("/Items", userId=jellyfin_user["Id"], **ITEM_QUERY)["Items"]
    by_path = {item["Path"]: item for item in jellyfin_items if item.get("Path")}

    actions = plan_actions(emby_items, by_path)
    writes = 0
    for decision, item, target, update in actions:
        print(f"{decision} | {item.get('Path') or item.get('Name')}", file=out)
        if update is not None and apply:
            jellyfin.request("POST", f"/UserItems/{target['Id']}/UserData",
                             {"userId": jellyfin_user["Id"]}, update)
            writes += 1

    counts = {label: sum(1 for a in actions if a[0] == label)
              for label in (WATCHED, POSITION, UNMATCHED, UP_TO_DATE)}
    print(file=out)
    print(", ".join(f"{label}: {count}" for label, count in counts.items()), file=out)
    print(f"escritas no Jellyfin: {writes}" + ("" if apply else " (simulação; use --apply para gravar)"), file=out)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--emby-url", default="http://127.0.0.1:8097")
    parser.add_argument("--jellyfin-url", default="http://127.0.0.1:8096")
    parser.add_argument("--emby-user", help="padrão: o único usuário do Emby")
    parser.add_argument("--jellyfin-user", help="padrão: o mesmo nome do usuário do Emby")
    parser.add_argument("--apply", action="store_true", help="grava no Jellyfin; sem isso, só simula")
    args = parser.parse_args(argv)

    keys = {name: os.environ.get(name) for name in ("EMBY_API_KEY", "JELLYFIN_API_KEY")}
    missing = [name for name, value in keys.items() if not value]
    if missing:
        sys.exit(f"Erro: defina {' e '.join(missing)} no ambiente.")

    emby = Server("Emby", args.emby_url, {"X-Emby-Token": keys["EMBY_API_KEY"]})
    jellyfin = Server("Jellyfin", args.jellyfin_url,
                      {"Authorization": f'MediaBrowser Token="{keys["JELLYFIN_API_KEY"]}"'})
    try:
        return run(emby, jellyfin, args.emby_user, args.jellyfin_user, args.apply)
    except Rejected as rejected:
        sys.exit(f"Erro: o {rejected} recusou a chave de API (401).")


if __name__ == "__main__":
    sys.exit(main())
