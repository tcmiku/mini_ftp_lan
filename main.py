import sys
import os

# 处理PyInstaller打包后的路径
if getattr(sys, 'frozen', False):
    # 运行在打包后的环境
    BASE_DIR = sys._MEIPASS
    # 添加导入路径
    sys.path.append(BASE_DIR)
else:
    # 运行在开发环境
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    # 添加src目录到导入路径
    sys.path.append(os.path.join(BASE_DIR, 'src'))

# 导入必要的模块
from PyQt5.QtWidgets import QApplication
from logger import logger
from app import MiniFtpApp

if __name__ == "__main__":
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
        print(f"错误: {str(e)}")  # 确保在控制台也能看到错误
        sys.exit(1)