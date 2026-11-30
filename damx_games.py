"""Discover locally installed games from common Linux game launchers."""

import json
import os
import re
import sqlite3
from typing import Dict, List, Set


def _unique_games(games: List[Dict[str, str]]) -> List[Dict[str, str]]:
    seen: Set[tuple] = set()
    result = []
    for game in games:
        key = (game["launcher"], game["name"].casefold())
        if key not in seen:
            seen.add(key)
            result.append(game)
    return sorted(result, key=lambda game: (game["launcher"], game["name"].casefold()))


def _steam_games(home: str) -> List[Dict[str, str]]:
    roots = [os.path.join(home, ".steam/steam"), os.path.join(home, ".local/share/Steam")]
    games, libraries = [], set()
    for root in roots:
        if os.path.isdir(root):
            libraries.add(os.path.realpath(root))
    for root in list(libraries):
        vdf = os.path.join(root, "steamapps/libraryfolders.vdf")
        try:
            with open(vdf, encoding="utf-8", errors="replace") as stream:
                libraries.update(os.path.realpath(path.replace("\\\\", "\\"))
                                 for path in re.findall(r'"path"\s+"([^"]+)"', stream.read()))
        except OSError:
            pass
    for library in libraries:
        steamapps = os.path.join(library, "steamapps")
        try:
            manifests = os.listdir(steamapps)
        except OSError:
            continue
        for filename in manifests:
            match = re.fullmatch(r"appmanifest_(\d+)\.acf", filename)
            if not match:
                continue
            try:
                with open(os.path.join(steamapps, filename), encoding="utf-8", errors="replace") as stream:
                    content = stream.read()
                name = re.search(r'"name"\s+"([^"]+)"', content)
                state = re.search(r'"StateFlags"\s+"(\d+)"', content)
                if name and state and int(state.group(1)) & 4:
                    games.append({"name": name.group(1), "launcher": "Steam", "id": match.group(1)})
            except OSError:
                continue
    return games


def _heroic_games(home: str) -> List[Dict[str, str]]:
    paths = [os.path.join(home, ".config/heroic/installed.json"),
             os.path.join(home, ".var/app/com.heroicgameslauncher.hgl/config/heroic/installed.json")]
    games = []
    for path in paths:
        try:
            with open(path, encoding="utf-8") as stream:
                data = json.load(stream)
        except (OSError, ValueError):
            continue
        # Heroic stores installed games grouped by store (Epic, GOG, Amazon).
        if isinstance(data, dict):
            for store, entries in data.items():
                if not isinstance(entries, list):
                    continue
                for entry in entries:
                    if isinstance(entry, dict):
                        name = entry.get("title") or entry.get("name") or entry.get("app_name")
                        if name:
                            games.append({"name": str(name), "launcher": "Heroic", "id": str(entry.get("app_name", ""))})
        elif isinstance(data, list):
            for entry in data:
                if isinstance(entry, dict) and (name := (entry.get("title") or entry.get("name"))):
                    games.append({"name": str(name), "launcher": "Heroic", "id": str(entry.get("app_name", ""))})
    return games


def _lutris_games(home: str) -> List[Dict[str, str]]:
    paths = [os.path.join(home, ".local/share/lutris/pga.db"),
             os.path.join(home, ".var/app/net.lutris.Lutris/data/lutris/pga.db")]
    games = []
    for path in paths:
        if not os.path.isfile(path):
            continue
        try:
            # Open read-only; SQLite may otherwise create or alter a database.
            connection = sqlite3.connect("file:" + path + "?mode=ro", uri=True, timeout=1)
            columns = {row[1] for row in connection.execute("PRAGMA table_info(games)")}
            if "name" not in columns:
                connection.close()
                continue
            selected = [column for column in ("name", "slug", "runner", "installed") if column in columns]
            rows = connection.execute("SELECT " + ", ".join(selected) + " FROM games").fetchall()
            connection.close()
            for row in rows:
                entry = dict(zip(selected, row))
                if entry.get("name") and entry.get("installed", 1) not in (0, "0", False):
                    games.append({"name": str(entry["name"]), "launcher": "Lutris", "id": str(entry.get("slug") or "")})
        except sqlite3.Error:
            continue
    return games


def find_installed_games(home: str = None) -> List[Dict[str, str]]:
    """Return installed games visible in Steam, Heroic, and Lutris local metadata."""
    home = home or os.path.expanduser("~")
    return _unique_games(_steam_games(home) + _heroic_games(home) + _lutris_games(home))
