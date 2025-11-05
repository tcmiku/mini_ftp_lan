import logging
import os
import sys
import datetime

# 处理PyInstaller打包后的路径
if getattr(sys, 'frozen', False):
    # 运行在打包后的环境
    BASE_DIR = sys._MEIPASS
else:
    # 运行在开发环境
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

class Logger:
    def __init__(self, name='ftp_app', level=logging.INFO):
        # 创建logger实例
        self.logger = logging.getLogger(name)
        self.logger.setLevel(level)  # 设置全局日志级别
        
        # 对于打包后的应用，日志应该保存在用户目录
        if getattr(sys, 'frozen', False):
            # Windows应用标准做法：将日志保存在用户目录的AppData文件夹
            log_dir = os.path.join(os.path.expanduser('~'), '.mini_ftp_lan', 'logs')
        else:
            # 开发环境：保存在项目目录下
            log_dir = os.path.join(BASE_DIR, 'data', 'logs')
        
        os.makedirs(log_dir, exist_ok=True)
        
        # 生成日志文件名（按日期）
        today = datetime.now().strftime('%Y-%m-%d')
        log_file = os.path.join(log_dir, f'{name}_{today}.log')
        
        # 避免重复添加handler
        if not self.logger.handlers:
            # 创建文件handler - 保存到文件
            file_handler = logging.FileHandler(log_file, encoding='utf-8')
            file_handler.setLevel(logging.INFO)  # 文件日志级别
            
            # 创建控制台handler - 输出到控制台
            console_handler = logging.StreamHandler()
            console_handler.setLevel(logging.DEBUG)  # 控制台日志级别
            
            # 定义日志格式
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
            
            # 为handler设置格式
            file_handler.setFormatter(formatter)
            console_handler.setFormatter(formatter)
            
            # 添加handler到logger
            self.logger.addHandler(file_handler)
            self.logger.addHandler(console_handler)
    
    def debug(self, message):
        """记录调试信息"""
        self.logger.debug(message)
    
    def info(self, message):
        """记录一般信息"""
        self.logger.info(message)
    
    def warning(self, message):
        """记录警告信息"""
        self.logger.warning(message)
    
    def error(self, message):
        """记录错误信息"""
        self.logger.error(message)
    
    def critical(self, message):
        """记录严重错误信息"""
        self.logger.critical(message)

# 创建全局logger实例
logger = Logger()