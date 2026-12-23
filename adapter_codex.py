"""Opt-in adapter for a locally installed Codex CLI. Called by productivity.execute()."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapter_common import entry

# Unsupported flags deliberately stop the invocation. Never retry with relaxed controls.
_OFF = ('shell_tool', 'shell_snapshot', 'auth_elicitation', 'browser_use', 'in_app_browser',
        'computer_use', 'apps', 'plugins', 'hooks', 'multi_agent', 'skill_search',
        'skill_mcp_dependency_install', 'image_generation', 'view_image', 'code_mode',
        'code_mode_host', 'browser_use_external', 'browser_use_full_cdp_access', 'remote_plugin',
        'in_app_local_automation', 'workspace_dependencies', 'multi_agent_v2', 'tool_suggest')


def command(model, output):
    args = ['exec', '--skip-git-repo-check', '--ignore-user-config', '--ephemeral',
            '--sandbox', 'read-only', '--color', 'never', '--config', 'web_search="disabled"',
            '--config', 'mcp_servers={}', '--config', 'shell_environment_policy.inherit="none"',
             '--enable', 'skip_host_skill_discovery']
    for feature in _OFF:
        args.extend(['--disable', feature])
    return [*args, '--model', model, '--output-last-message', str(output), '-']


if __name__ == '__main__':
    entry('codex', command, file_output=True)
