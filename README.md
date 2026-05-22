# linwin - Linux command simulator for Windows

在 Windows 上像 Linux 一样使用命令行。
支持单次命令翻译、交互式 Shell、目录映射、脚本运行、命令历史、别名等功能。

## 安装

1. 安装 Python 3.6+
2. （可选）安装 `pyreadline3` 获得命令历史和自动补全：
   ```bash
   pip install pyreadline3
```

1. 下载 linwin.py 或使用 exe 版本（见 Releases）

使用

```bash
# 单次命令
python linwin.py ls -la
python linwin.py grep error log.txt
python linwin.py ./deploy.sh

# 交互模式
python linwin.py --cmd
```

详细文档见 Wiki。

配置文件

支持 ~/.linwinrc 或当前目录 .linwinrc，格式为 JSON（可带注释）。

许可证

MIT License
