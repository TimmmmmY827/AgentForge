"""Allow ``python -m agentforge`` to run the command-line interface."""

from agentforge.main import main


raise SystemExit(main())
