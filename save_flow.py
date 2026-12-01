"""Saves a flow you exported from Langflow, so LFX can run it. From the project folder:

    esp-venv/bin/python save_flow.py ~/Downloads/"ESP32 Agent.json"

It checks that the flow matches the project. It also removes passwords, account
details, and private paths, so langflow_app/agent_flow.json is safe to commit. It
doesn't change the exported file.
"""

import argparse
import json
import sys
from pathlib import Path

from langflow_app import flow_file
from langflow_app.flow_file import FlowError


def main() -> int:
    parser = argparse.ArgumentParser(description="Save a flow exported from Langflow.")
    parser.add_argument("exported", type=Path, help="the file you exported from Langflow")
    try:
        flow = flow_file.clean(flow_file.load(parser.parse_args().exported))
        flow_file.check(flow)
    except FlowError as e:
        print(f"NOT SAVED: {e}")
        return 1
    flow_file.FLOW.write_text(json.dumps(flow, indent=2, ensure_ascii=False) + "\n",
                              encoding="utf-8")
    print(f"Saved {flow_file.FLOW.relative_to(flow_file.PROJECT)}. It matches the project, "
          "and your project path, username, and passwords were left out.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
