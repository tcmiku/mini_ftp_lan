import sys
import os
import configparser

# 处理PyInstaller打包后的路径
if getattr(sys, 'frozen', False):
    # 运行在打包后的环境
    BASE_DIR = sys._MEIPASS
    # 添加导入路径（确保包含src目录）
    sys.path.append(BASE_DIR)
    sys.path.append(os.path.join(BASE_DIR, 'src'))
else:
    # 运行在开发环境
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    # 添加src目录到导入路径
    sys.path.append(os.path.join(BASE_DIR, 'src'))

# 先读取配置文件以确定是否需要显示控制台
config = configparser.ConfigParser()
config_path = os.path.join(BASE_DIR, 'config.ini')
show_console = False

if os.path.exists(config_path):
    config.read(config_path, encoding='utf-8')
    if 'App' in config and 'debug' in config['App']:
        show_console = config.getboolean('App', 'debug', fallback=False)

# 导入必要的模块
from PyQt5.QtWidgets import QApplication
from logger import logger
from app import MiniFtpApp

if __name__ == "__main__":
    # 根据debug配置决定是否隐藏控制台窗口
    if not show_console and getattr(sys, 'frozen', False):
        # 在Windows上隐藏控制台窗口
        import ctypes
        ctypes.windll.kernel32.FreeConsole()
    
    try:
        logger.info("Mini FTP应用程序启动")
        app = QApplication(sys.argv)
        window = MiniFtpApp()
        window.show()
        exit_code = app.exec_()
        logger.info(f"Mini FTP应用程序正常退出，退出代码: {exit_code}")
        sys.exit(exit_code)
    except Exception as e:
        logger.critical(f"Mini FTP应用程序异常退出: {str(e)}")
        # 如果是调试模式，打印错误到控制台
        if show_console:
            print(f"错误: {str(e)}")
        sys.exit(1)