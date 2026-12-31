def build_extra_tools(wrap) -> dict:
    def yt_status(args: dict) -> dict:
        import dive_yt
        urls = args.get("urls")
        if not isinstance(urls, list) or not urls:
            return {"ok": False, "error": "missing: urls"}
        results = [dive_yt.check(url) for url in urls]
        all_ok = all(r.get("ok", False) for r in results)
        return {"ok": all_ok, "results": results}

    def explore(args: dict) -> dict:
        import bg_backend
        import dive_explore
        title = args.get("title")
        if not isinstance(title, str) or not title:
            return {"ok": False, "error": "missing: title"}
        query = args.get("query")
        limit = args.get("limit", 40)

        snap = bg_backend.uia_snapshot(title)
        stop_err = bg_backend.check_stop_ui(snap)
        if stop_err:
            return stop_err
        if not snap.get("found"):
            return {"ok": False, "error": "window_not_found"}

        if query is not None:
            steps = dive_explore.draft_steps(snap, title, query)
            return {"ok": True, "steps": steps}
        else:
            elements = dive_explore.actionable(snap, limit=limit)
            return {"ok": True, "elements": elements}

    return {
        "yt_status": {
            "description": "Check YouTube video public status for a list of URLs or IDs",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "urls": {"type": "array", "items": {"type": "string"}}
                },
                "required": ["urls"]
            },
            "fn": wrap(yt_status)
        },
        "explore": {
            "description": "Explore UI elements or draft steps for a window",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "query": {"type": "array", "items": {"type": "string"}},
                    "limit": {"type": "integer"}
                },
                "required": ["title"]
            },
            "fn": wrap(explore)
        }
    }
