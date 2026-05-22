#!/usr/bin/env python3
"""
linwin - Linux command simulator for Windows
Supports config file ~/.linwinrc, path mapping, script preprocessing,
command history, alias, man multi-section, multi-language, Tab completion.
Usage:
    linwin [--cmd]                 # enter interactive mode
    linwin <command> [args...]     # single execution
    linwin --help / --version
"""

import sys
import os
import subprocess
import shlex
import re
import json
import tempfile
import shutil
import urllib.request
import atexit
import locale
import glob

# ================================================
# 0. Multi-language support
# ================================================
MESSAGES = {
    "linwin - Linux command simulator for Windows\nSupports config file ~/.linwinrc, path mapping, script preprocessing,\ncommand history, alias, man multi-section, multi-language, Tab completion.\nUsage:\n    linwin [--cmd]                 # enter interactive mode\n    linwin <command> [args...]     # single execution\n    linwin --help / --version":
    "linwin - 在 Windows 上像 Linux 一样使用命令行\n支持配置文件 ~/.linwinrc，目录映射，脚本路径替换，\n命令历史与补全，alias，man 多章节，多语言，Tab 补全。\n用法：\n    linwin [--cmd]                 # 进入交互模式\n    linwin <command> [args...]     # 单次执行\n    linwin --help / --version",
    
    "Loaded config: {}": "已加载配置: {}",
    "Config file {} read failed: {}": "配置文件 {} 读取失败: {}",
    "Warning: configured Bash path '{}' does not exist, will auto-search.": 
        "警告：配置的 Bash 路径 '{}' 不存在，将自动搜索。",
    "Script path preprocessing completed, temp file: {}": 
        "脚本路径预处理完成，临时文件: {}",
    "Cannot read script: {}": "无法读取脚本: {}",
    "linwin interactive mode (type 'exit' to quit)": 
        "linwin 交互模式 (输入 'exit' 退出)",
    "Built-in commands: cd, export KEY=VALUE, alias name='command'": 
        "内建命令: cd, export KEY=VALUE, alias name='command'",
    "Command history enabled (up/down arrows)": 
        "已启用命令历史（上下箭头）",
    "Tab completion enabled": "已启用 Tab 补全",
    "Tip: install pyreadline3 for command history and autocompletion": 
        "提示：安装 pyreadline3 可获得命令历史和自动补全",
    "Parse error: {}": "解析错误: {}",
    "cd: no previous directory": "cd: 没有上一个目录",
    "cd: no such file or directory: {}": "cd: 没有那个文件或目录: {}",
    "Forwarding to Bash for pipe/redirection": "转发到 Bash 处理管道/重定向",
    "Bash not found, cannot handle pipes/redirection": 
        "未找到 Bash，无法处理管道/重定向",
    "Error: Bash interpreter not found, cannot run script. Please install Git for Windows or WSL.": 
        "错误：未找到 Bash 解释器，无法运行脚本。请安装 Git for Windows 或 WSL。",
    "Command '{}' requires Bash, please install Git Bash or WSL.": 
        "命令 '{}' 需要 Bash 环境，请安装 Git Bash 或 WSL。",
    "{} mapped to Windows icacls, arguments incompatible, suggest using Bash.": 
        "{} 映射到 Windows icacls，参数不兼容，建议在 Bash 中执行。",
    "mkdir: missing operand": "mkdir: 缺少操作数",
    "rmdir: missing operand": "rmdir: 缺少操作数",
    "rmdir: failed to remove '{}': No such file or directory": 
        "rmdir: 删除 '{}' 失败: 没有那个文件或目录",
    "What manual page do you want?": "您想查看哪个手册页？",
    "No manual entry for {}": "没有 {} 的手册条目",
    "Online manual unavailable, trying WSL local man...": 
        "在线手册不可用，尝试使用 WSL 本地 man...",
    "Opening in browser: {}": "在浏览器中打开: {}",
    "touch: missing file operand": "touch: 缺少文件操作数",
    "touch: {}": "touch: {}",
    "rm: missing operand": "rm: 缺少操作数",
    "rm: cannot remove '{}': Is a directory": "rm: 无法删除 '{}': 是一个目录",
    "rm: cannot remove '{}': {}": "rm: 无法删除 '{}': {}",
    "cp: missing file operand": "cp: 缺少文件操作数",
    "cp: {}": "cp: {}",
    "mv: requires exactly two arguments (source and destination)": 
        "mv: 需要两个参数（源和目标）",
    "mv: {}": "mv: {}",
    "ln: missing operand": "ln: 缺少操作数",
    "ln: need target and link name": "ln: 需要目标和链接名",
    "Symbolic link created: {} -> {}": "创建符号链接: {} -> {}",
    "Creating symbolic link requires administrator privileges.": 
        "创建符号链接需要管理员权限。",
    "ln: {}": "ln: {}",
    "wc: missing file operand": "wc: 缺少文件操作数",
    "wc: {}": "wc: {}",
    "kill: missing operand": "kill: 缺少操作数",
    "kill: {}": "kill: {}",
    "ls execution failed: {}": "ls 执行失败: {}",
    "Command execution failed: {}": "命令执行失败: {}",
    "Unrecognized command '{}', and no Bash available.": 
        "未识别的命令 '{}'，且未安装 Bash。",
    "Command interrupted": "命令已中断",
    "Command execution error: {}": "命令执行异常: {}",
    "cd command can only be used in interactive mode (linwin --cmd).": 
        "cd 命令只能在交互模式 (linwin --cmd) 下使用。",
    "linwin v1.3": "linwin v1.3",
    "[linwin] => {}": "[linwin] => {}",
    "alias {}='{}'": "alias {}='{}'",
    "alias {}='{}' (not found)": "alias {}='{}' (未找到)",
    "Exit interactive mode": "退出交互模式",
    "linwin>": "linwin>",
}

class Translator:
    def __init__(self, lang='en'):
        self.lang = lang
    def t(self, text, *args, **kwargs):
        if self.lang == 'zh' and text in MESSAGES:
            template = MESSAGES[text]
        else:
            template = text
        return template.format(*args, **kwargs)

def get_system_lang():
    try:
        loc = locale.getlocale()[0]
        if loc and loc.startswith('zh'):
            return 'zh'
    except:
        pass
    return 'en'

TR = Translator('en')  # placeholder, updated after config load

def strip_json_comments(text):
    """Remove // and /* */ comments from JSON-like string"""
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.DOTALL)
    lines = []
    for line in text.split('\n'):
        if '//' in line:
            line = line[:line.index('//')]
        lines.append(line)
    return '\n'.join(lines)

# ================================================
# 1. Configuration loading
# ================================================
DEFAULT_CONFIG = {
    "bash_path": None,
    "command_map": {},
    "path_mapping": {
        "/bin": "C:\\Windows\\System32",
    },
    "script_preprocessor": True,
    "prompt_format": "linwin $PWD> ",
    "aliases": {},
    "language": ""
}

def load_config():
    global TR, ALIASES
    config = DEFAULT_CONFIG.copy()
    paths = []
    env_conf = os.environ.get("LINWIN_CONFIG")
    if env_conf:
        paths.append(env_conf)
    paths.append(".linwinrc")
    paths.append(os.path.expanduser("~/.linwinrc"))

    loaded_config = {}
    for p in paths:
        try:
            if p and os.path.isfile(p):
                with open(p, "r", encoding="utf-8") as f:
                    raw = f.read()
                clean = strip_json_comments(raw)
                loaded_config = json.loads(clean)
                print(f"[linwin] {TR.t('Loaded config: {}', p)}")
                break
        except Exception as e:
            print(f"[linwin] {TR.t('Config file {} read failed: {}', p, e)}")

    for key in config:
        if key in loaded_config:
            config[key] = loaded_config[key]

    lang = config["language"] or get_system_lang()
    TR = Translator(lang)

    if "/usr/bin" not in config["path_mapping"]:
        for candidate in [r"C:\Program Files", r"C:\Program Files (x86)"]:
            if os.path.isdir(candidate):
                config["path_mapping"]["/usr/bin"] = candidate
                break

    ALIASES.update(config.get("aliases", {}))
    return config

ALIASES = {}
CONFIG = load_config()

# ================================================
# 2. Command mapping table
# ================================================
CMD_MAP = {
    "ls": "__ls__",
    "ll": "dir",
    "clear": "cls",
    "cat": "type",
    "echo": "echo",
    "grep": "findstr",
    "ps": "tasklist",
    "which": "where",
    "man": "__man__",
    "touch": "__touch__",
    "rm": "__rm__",
    "cp": "__cp__",
    "mv": "__mv__",
    "ln": "__ln__",
    "chmod": "__chmod__",
    "chown": "__chown__",
    "wc": "__wc__",
    "kill": "__kill__",
    "mkdir": "__mkdir__",
    "rmdir": "__rmdir__",
    "diff": "__bash_needed__",
    "tar": "__bash_needed__",
    "gzip": "__bash_needed__",
    "sed": "__bash_needed__",
    "awk": "__bash_needed__",
}
if CONFIG.get("command_map"):
    CMD_MAP.update(CONFIG["command_map"])

# ================================================
# 3. Find Bash (support WSL)
# ================================================
BASH_EXE = None

def find_bash():
    global BASH_EXE
    if BASH_EXE is not None:
        return BASH_EXE
    if CONFIG.get("bash_path"):
        if os.path.isfile(CONFIG["bash_path"]):
            BASH_EXE = CONFIG["bash_path"]
            return BASH_EXE
        else:
            print(f"[linwin] {TR.t('Warning: configured Bash path \'{0}\' does not exist, will auto-search.', CONFIG['bash_path'])}")

    candidates = [
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files (x86)\Git\bin\bash.exe",
        r"C:\msys64\usr\bin\bash.exe",
        r"C:\cygwin64\bin\bash.exe",
        r"C:\tools\msys64\usr\bin\bash.exe",
    ]
    for p in candidates:
        if os.path.isfile(p):
            BASH_EXE = p
            return BASH_EXE
    try:
        subprocess.run(["wsl", "--status"], capture_output=True, check=True)
        BASH_EXE = "wsl"
        return BASH_EXE
    except Exception:
        pass
    return None

def is_wsl():
    return find_bash() == "wsl"

# ================================================
# 4. Path conversion
# ================================================
def apply_path_mapping(linux_path):
    if not linux_path or not linux_path.startswith("/"):
        return linux_path
    mapping = CONFIG.get("path_mapping", {})
    for src in sorted(mapping.keys(), key=len, reverse=True):
        if linux_path == src or linux_path.startswith(src + "/"):
            dst = mapping[src]
            remaining = linux_path[len(src):].lstrip("/")
            if remaining:
                return os.path.join(dst, remaining.replace("/", "\\"))
            else:
                return dst
    return linux_path

def to_win_path(path):
    if is_wsl():
        try:
            result = subprocess.run(
                ["wsl", "wslpath", "-a", path],
                capture_output=True, text=True, shell=False
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception:
            pass
    path = path.replace('\\', '/')
    m = re.match(r'^(?:/cygdrive)?/([a-zA-Z])(/.*)?$', path)
    if m:
        drive = m.group(1).upper() + ':'
        rest = m.group(2) if m.group(2) else '/'
        return drive + rest.replace('/', '\\')
    return apply_path_mapping(path)

def to_linux_path(win_path):
    if is_wsl():
        try:
            result = subprocess.run(
                ["wsl", "wslpath", "-u", win_path],
                capture_output=True, text=True
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception:
            pass
    win_path = win_path.replace('\\', '/')
    m = re.match(r'^([a-zA-Z]):(.*)', win_path)
    if m:
        drive = m.group(1).lower()
        rest = m.group(2)
        return f"/{drive}{rest}"
    return win_path

# ================================================
# 5. Script preprocessing & temp file cleanup
# ================================================
TEMP_FILES = []

def cleanup_temp_files():
    for f in TEMP_FILES:
        try:
            if os.path.isfile(f):
                os.unlink(f)
            elif os.path.isdir(f):
                shutil.rmtree(f)
        except Exception:
            pass

atexit.register(cleanup_temp_files)

def preprocess_script(script_path):
    if not CONFIG.get("script_preprocessor") or not CONFIG.get("path_mapping"):
        return script_path, False

    try:
        with open(script_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        print(f"[linwin] {TR.t('Cannot read script: {}', e)}")
        return script_path, False

    mapping = CONFIG["path_mapping"]
    modified = False

    for src, dst in mapping.items():
        dst_bash = dst.replace("\\", "/")
        pattern = r'(?<=[\s"\'`;|&]|^)' + re.escape(src) + r'(?=[\s"\'`;|&]|$)'
        new_content = re.sub(pattern, dst_bash, content)
        if new_content != content:
            modified = True
            content = new_content

    if not modified:
        return script_path, False

    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".sh", delete=False, encoding="utf-8")
    tmp.write(content)
    tmp.close()
    TEMP_FILES.append(tmp.name)
    print(f"[linwin] {TR.t('Script path preprocessing completed, temp file: {}', tmp.name)}")
    return tmp.name, True

def is_script_file(cmd):
    if cmd.endswith('.sh'):
        return True
    if os.path.isfile(cmd):
        try:
            with open(cmd, 'r', encoding='utf-8') as f:
                first_line = f.readline().strip()
                if first_line.startswith('#!') and ('bash' in first_line or 'sh' in first_line):
                    return True
        except Exception:
            pass
    return False

# ================================================
# 6. Interactive mode: history, completion, alias, export
# ================================================
try:
    import readline
    HISTORY_FILE = os.path.expanduser("~/.linwin_history")
    def setup_readline():
        if os.path.isfile(HISTORY_FILE):
            readline.read_history_file(HISTORY_FILE)
        readline.set_history_length(1000)
    def save_history():
        if readline:
            try:
                last_line = readline.get_history_item(readline.get_current_history_length())
                if last_line:
                    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
                        f.write(last_line + "\n")
            except Exception:
                pass
except ImportError:
    readline = None
    HISTORY_FILE = None
    def setup_readline(): pass
    def save_history(): pass

ALIASES = {}   # will be filled by load_config

def save_aliases_to_config(aliases):
    config_path = os.path.expanduser("~/.linwinrc")
    try:
        if os.path.isfile(config_path):
            with open(config_path, "r", encoding="utf-8") as f:
                raw = f.read()
            clean = strip_json_comments(raw)
            config = json.loads(clean)
        else:
            config = {}
        config["aliases"] = aliases
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
    except Exception:
        pass

def make_completer():
    """Build a completer function that suggests commands or files."""
    builtins = ['cd', 'export', 'alias', 'exit', 'quit', 'logout']
    mapped = list(CMD_MAP.keys())
    aliases = list(ALIASES.keys())
    all_commands = sorted(set(builtins + mapped + aliases))

    def completer(text, state):
        beg = readline.get_begidx()
        if beg == 0:
            # Command completion
            matches = [c for c in all_commands if c.startswith(text)]
        else:
            # File/directory completion
            try:
                expanded = os.path.expanduser(text)
                candidates = glob.glob(expanded + '*')
                matches = []
                for c in candidates:
                    if os.path.isdir(c):
                        matches.append(c + os.sep)
                    else:
                        matches.append(c)
            except Exception:
                matches = []
        try:
            return matches[state]
        except IndexError:
            return None
    return completer

def interactive_mode():
    prompt_template = CONFIG.get("prompt_format", "linwin $PWD> ")
    print(TR.t("linwin interactive mode (type 'exit' to quit)"))
    print(TR.t("Built-in commands: cd, export KEY=VALUE, alias name='command'"))
    if readline:
        setup_readline()
        readline.set_completer(make_completer())
        readline.parse_and_bind("tab: complete")
        print(TR.t("Command history enabled (up/down arrows)"))
        print(TR.t("Tab completion enabled"))
    else:
        print(TR.t("Tip: install pyreadline3 for command history and autocompletion"))

    session_env = os.environ.copy()

    while True:
        try:
            pwd = os.getcwd()
            display_path = to_linux_path(pwd) if CONFIG.get("show_linux_path", True) else pwd
            prompt = prompt_template.replace("$PWD", display_path)
            line = input(prompt)
        except KeyboardInterrupt:
            print("^C")
            continue
        except EOFError:
            print()
            break
        line = line.strip()
        if not line:
            continue
        if line.lower() in ('exit', 'quit', 'logout'):
            break

        try:
            parts = shlex.split(line)
        except ValueError as e:
            print(TR.t("Parse error: {}", e))
            continue
        if not parts:
            continue

        cmd = parts[0]
        args = parts[1:]

        if cmd == "cd":
            handle_cd(args)
            save_history()
            continue
        elif cmd == "export":
            if args and '=' in args[0]:
                key, val = args[0].split('=', 1)
                session_env[key] = val
                os.environ[key] = val
                print(f"{key}={val}")
            else:
                for k, v in session_env.items():
                    print(f"export {k}={v}")
            save_history()
            continue
        elif cmd == "alias":
            if not args:
                for k, v in ALIASES.items():
                    print(TR.t("alias {}='{}'", k, v))
            elif '=' in args[0]:
                key, val = args[0].split('=', 1)
                ALIASES[key] = val.strip("'\"")
                print(TR.t("alias {}='{}'", key, ALIASES[key]))
                save_aliases_to_config(ALIASES)
            else:
                if args[0] in ALIASES:
                    print(TR.t("alias {}='{}'", args[0], ALIASES[args[0]]))
                else:
                    print(TR.t("alias {}='{}' (not found)", args[0], args[0]))
            save_history()
            continue

        if cmd in ALIASES:
            expanded = ALIASES[cmd] + ' ' + ' '.join(shlex.quote(a) for a in args)
            try:
                parts = shlex.split(expanded)
            except ValueError as e:
                print(TR.t("Parse error: {}", e))
                continue
            if parts:
                cmd = parts[0]
                args = parts[1:]

        run_command(cmd, args, foreground=False)
        save_history()

    print(TR.t("Exit interactive mode"))

# ================================================
# 7. cd built-in
# ================================================
class DirectoryHistory:
    def __init__(self):
        self._previous = None
        self._current = os.getcwd()

    def change_to(self, new_dir):
        if not os.path.isdir(new_dir):
            return False
        abs_new = os.path.abspath(new_dir)
        self._previous = self._current
        self._current = abs_new
        os.chdir(abs_new)
        return True

    def go_back(self):
        if self._previous is None:
            print(TR.t("cd: no previous directory"))
            return False
        self._previous, self._current = self._current, self._previous
        os.chdir(self._current)
        print(self._current)
        return True

_dir_hist = DirectoryHistory()

def handle_cd(args):
    if not args:
        target = os.path.expanduser("~")
    elif args[0] == "-":
        return _dir_hist.go_back()
    else:
        target = args[0]

    if target.startswith("~"):
        target = os.path.expanduser(target)

    if target.startswith("/"):
        target = to_win_path(target)

    abs_target = os.path.abspath(target)
    if os.path.isdir(abs_target):
        _dir_hist.change_to(abs_target)
    else:
        print(TR.t("cd: no such file or directory: {}", target))

# ================================================
# 8. Core command execution
# ================================================
def run_command(cmd, args, foreground=True):
    full_input = ' '.join([cmd] + args)

    if any(ch in full_input for ch in ['|', '>', '<', '&', ';']):
        bash = find_bash()
        if bash:
            print(f"[linwin] {TR.t('Forwarding to Bash for pipe/redirection')}")
            if bash == "wsl":
                exec_cmd(["wsl", "--", "bash", "-c", full_input], foreground)
            else:
                exec_cmd([bash, "-c", full_input], foreground)
        else:
            print(f"[linwin] {TR.t('Bash not found, cannot handle pipes/redirection')}")
        return

    if is_script_file(cmd):
        bash = find_bash()
        if not bash:
            print(f"[linwin] {TR.t('Error: Bash interpreter not found, cannot run script. Please install Git for Windows or WSL.')}")
            return
        processed_script, need_cleanup = preprocess_script(cmd)
        script_abs = os.path.abspath(processed_script) if not os.path.isabs(processed_script) else processed_script
        if bash == "wsl":
            cmd_list = ["wsl", "-e", "bash", script_abs] + args
        else:
            cmd_list = [bash, script_abs] + args
        exec_cmd(cmd_list, foreground)
        return

    mapped = CMD_MAP.get(cmd)
    if mapped == "__bash_needed__":
        bash = find_bash()
        if bash:
            if bash == "wsl":
                exec_cmd(["wsl", "--", cmd] + args, foreground)
            else:
                cmd_str = ' '.join(shlex.quote(a) for a in [cmd] + args)
                exec_cmd([bash, "-c", cmd_str], foreground)
        else:
            print(TR.t("Command '{}' requires Bash, please install Git Bash or WSL.", cmd))
        return

    if cmd == "ls":
        handle_ls(args)
        return
    elif cmd == "touch":
        handle_touch(args)
        return
    elif cmd == "rm":
        handle_rm(args)
        return
    elif cmd == "cp":
        handle_cp(args)
        return
    elif cmd == "mv":
        handle_mv(args)
        return
    elif cmd == "ln":
        handle_ln(args)
        return
    elif cmd in ("chmod", "chown"):
        print(TR.t("{} mapped to Windows icacls, arguments incompatible, suggest using Bash.", cmd))
        return
    elif cmd == "wc":
        handle_wc(args)
        return
    elif cmd == "kill":
        handle_kill(args)
        return
    elif cmd == "mkdir":
        if not args:
            print(TR.t("mkdir: missing operand"))
            return
        for d in args:
            os.makedirs(to_win_path(d) if d.startswith('/') else d, exist_ok=True)
        return
    elif cmd == "rmdir":
        if not args:
            print(TR.t("rmdir: missing operand"))
            return
        for d in args:
            win_d = to_win_path(d) if d.startswith('/') else d
            if os.path.isdir(win_d):
                shutil.rmtree(win_d)
            else:
                print(TR.t("rmdir: failed to remove '{}': No such file or directory", d))
        return
    elif cmd == "man":
        handle_man(args)
        return
    elif cmd == "pwd":
        if CONFIG.get("show_linux_path", True):
            print(to_linux_path(os.getcwd()))
        else:
            print(os.getcwd())
        return

    if mapped and not mapped.startswith("__"):
        win_cmd = mapped
        converted_args = []
        for arg in args:
            if arg.startswith('/') and not arg.startswith('//'):
                converted_args.append(to_win_path(arg))
            else:
                converted_args.append(arg)
        full = [win_cmd] + converted_args
        print(TR.t("[linwin] => {}", ' '.join(full)))
        try:
            subprocess.run(full, shell=True)
        except Exception as e:
            print(TR.t("Command execution failed: {}", e))
        return

    bash = find_bash()
    if bash:
        if bash == "wsl":
            exec_cmd(["wsl", "--", cmd] + args, foreground)
        else:
            cmd_str = ' '.join(shlex.quote(a) for a in [cmd] + args)
            exec_cmd([bash, "-c", cmd_str], foreground)
    else:
        print(TR.t("Unrecognized command '{}', and no Bash available.", cmd))

def exec_cmd(cmd_list, foreground):
    try:
        if foreground:
            os.execvp(cmd_list[0], cmd_list)
        else:
            process = subprocess.Popen(cmd_list)
            process.wait()
    except KeyboardInterrupt:
        print(f"\n[linwin] {TR.t('Command interrupted')}")
    except Exception as e:
        print(TR.t("Command execution error: {}", e))

# ---- Command implementations ----

def handle_ls(args):
    dir_args = []
    paths = []
    for a in args:
        if a == "-l":
            dir_args.extend(["/q", "/n"])
        elif a == "-a":
            dir_args.append("/a")
        elif a == "-h":
            dir_args.append("/-C")
        elif a in ("-la", "-al"):
            dir_args.extend(["/q", "/n", "/a"])
        elif a.startswith('-'):
            dir_args.append(a)
        else:
            paths.append(a)
    converted_paths = [to_win_path(p) if p.startswith('/') else p for p in paths]
    full = ["dir"] + dir_args + converted_paths
    print(TR.t("[linwin] => {}", ' '.join(full)))
    try:
        subprocess.run(full, shell=True)
    except Exception as e:
        print(TR.t("ls execution failed: {}", e))

def handle_touch(args):
    if not args:
        print(TR.t("touch: missing file operand"))
        return
    for fname in args:
        win_f = to_win_path(fname) if fname.startswith('/') else fname
        if os.path.exists(win_f):
            try:
                os.utime(win_f, None)
            except Exception as e:
                print(TR.t("touch: {}", e))
        else:
            try:
                open(win_f, 'a').close()
            except Exception as e:
                print(TR.t("touch: {}", e))

def handle_rm(args):
    if not args:
        print(TR.t("rm: missing operand"))
        return
    recursive = False
    force = False
    files = []
    for a in args:
        if a in ("-r", "-R"):
            recursive = True
        elif a == "-f":
            force = True
        else:
            files.append(a)
    if not files:
        print(TR.t("rm: missing operand"))
        return
    for f in files:
        win_f = to_win_path(f) if f.startswith('/') else f
        if os.path.isdir(win_f) and not recursive:
            print(TR.t("rm: cannot remove '{}': Is a directory", f))
            continue
        try:
            if recursive and os.path.isdir(win_f):
                shutil.rmtree(win_f)
            else:
                os.remove(win_f)
        except Exception as e:
            if not force:
                print(TR.t("rm: cannot remove '{}': {}", f, e))

def handle_cp(args):
    if len(args) < 2:
        print(TR.t("cp: missing file operand"))
        return
    *sources, dest = args
    dest_win = to_win_path(dest) if dest.startswith('/') else dest
    for src in sources:
        src_win = to_win_path(src) if src.startswith('/') else src
        try:
            if os.path.isdir(src_win):
                shutil.copytree(src_win, os.path.join(dest_win, os.path.basename(src_win)))
            else:
                shutil.copy2(src_win, dest_win)
        except Exception as e:
            print(TR.t("cp: {}", e))

def handle_mv(args):
    if len(args) != 2:
        print(TR.t("mv: requires exactly two arguments (source and destination)"))
        return
    src, dest = args
    src_win = to_win_path(src) if src.startswith('/') else src
    dest_win = to_win_path(dest) if dest.startswith('/') else dest
    try:
        shutil.move(src_win, dest_win)
    except Exception as e:
        print(TR.t("mv: {}", e))

def handle_ln(args):
    if not args:
        print(TR.t("ln: missing operand"))
        return
    if args[0] == "-s":
        args.pop(0)
    if len(args) != 2:
        print(TR.t("ln: need target and link name"))
        return
    target, link = args
    target_win = to_win_path(target) if target.startswith('/') else target
    link_win = to_win_path(link) if link.startswith('/') else link
    try:
        subprocess.run(["cmd", "/c", "mklink", link_win, target_win], check=True)
        print(TR.t("Symbolic link created: {} -> {}", link_win, target_win))
    except subprocess.CalledProcessError:
        print(TR.t("Creating symbolic link requires administrator privileges."))
    except Exception as e:
        print(TR.t("ln: {}", e))

def handle_wc(args):
    if not args:
        print(TR.t("wc: missing file operand"))
        return
    options = ""
    files = []
    for a in args:
        if a.startswith('-'):
            options += a[1:]
        else:
            files.append(a)
    if not files:
        print(TR.t("wc: missing file operand"))
        return
    for f in files:
        win_f = to_win_path(f) if f.startswith('/') else f
        try:
            with open(win_f, 'r', encoding='utf-8', errors='ignore') as fp:
                content = fp.read()
            lines = content.count('\n')
            words = len(content.split())
            chars = len(content)
            parts = []
            if 'l' in options or not options:
                parts.append(str(lines))
            if 'w' in options:
                parts.append(str(words))
            if 'c' in options:
                parts.append(str(chars))
            print(' '.join(parts), f)
        except Exception as e:
            print(TR.t("wc: {}", e))

def handle_kill(args):
    if not args:
        print(TR.t("kill: missing operand"))
        return
    force = False
    remaining = []
    for a in args:
        if a == "-9":
            force = True
        elif not a.startswith('-'):
            remaining.append(a)
    if not remaining:
        print(TR.t("kill: missing operand"))
        return
    for pid in remaining:
        try:
            cmd = ["taskkill"]
            if force:
                cmd.append("/F")
            if pid.isdigit():
                cmd.extend(["/PID", pid])
            else:
                cmd.extend(["/IM", pid])
            subprocess.run(cmd, check=False)
        except Exception as e:
            print(TR.t("kill: {}", e))

def handle_man(args):
    if not args:
        print(TR.t("What manual page do you want?"))
        return
    cmd = args[0]
    sections = [1, 2, 3, 5, 7, 8]
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    }
    for sec in sections:
        url = f"https://man7.org/linux/man-pages/man{sec}/{cmd}.{sec}.html"
        try:
            req = urllib.request.Request(url, method='GET', headers=headers)
            with urllib.request.urlopen(req, timeout=3) as response:
                if response.status == 200:
                    import webbrowser
                    webbrowser.open(url)
                    print(TR.t("Opening in browser: {}", url))
                    return
        except Exception:
            continue

    bash = find_bash()
    if bash == "wsl":
        print(TR.t("Online manual unavailable, trying WSL local man..."))
        subprocess.run(["wsl", "man", cmd])
        return
    print(TR.t("No manual entry for {}", cmd))

# ================================================
# 9. Main entry
# ================================================
def main():
    if '--help' in sys.argv or '-h' in sys.argv:
        print(TR.t(__doc__))
        sys.exit(0)
    if '--version' in sys.argv or '-V' in sys.argv:
        print(TR.t("linwin v1.3"))
        sys.exit(0)

    if len(sys.argv) < 2 or sys.argv[1] == '--cmd':
        interactive_mode()
        return

    cmd = sys.argv[1]
    args = sys.argv[2:]

    if cmd == "cd":
        print(TR.t("cd command can only be used in interactive mode (linwin --cmd)."))
        return

    run_command(cmd, args, foreground=True)

if __name__ == "__main__":
    main()