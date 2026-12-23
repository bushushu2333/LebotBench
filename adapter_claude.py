"""Opt-in adapter for a locally installed Claude Code CLI. Called by productivity.execute()."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapter_common import entry


def command(model, _output):
    return ['--print', '--restricted', '--no-session-persistence', '--no-chrome',
            '--disable-slash-commands', '--strict-mcp-config', '--tools', '',
            '--permission-prompts', 'none', '--input-format', 'text',
            '--output-format', 'json', '--model', model]


if __name__ == '__main__':
    entry('claude', command, file_output=False)
