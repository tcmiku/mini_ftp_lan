from PyQt5.QtWidgets import QMainWindow, QTabWidget, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QFileDialog, QListWidget, QMessageBox, QSplitter, QFrame, QCheckBox, QGroupBox, QFormLayout, QTextEdit, QScrollArea, QComboBox
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QPoint, QRectF
from PyQt5.QtGui import QIcon, QPalette, QColor, QPainter, QBrush, QFont, QPixmap, QTransform
import os
import sys
import socket
import ipaddress
from concurrent.futures import ThreadPoolExecutor
import time
import configparser
import subprocess
import platform
# 处理PyInstaller打包后的路径
if getattr(sys, 'frozen', False):
    # 运行在打包后的环境
    BASE_DIR = sys._MEIPASS
else:
    # 运行在开发环境
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 添加导入路径
sys.path.append(os.path.join(BASE_DIR, 'src'))

from src.ftp_server import FtpServer
from src.ftp_client import FtpClient
from src.logger import logger

class FtpConnectionThread(QThread):
    # 定义信号
    connected = pyqtSignal(bool)
    error = pyqtSignal(str)
    
    def __init__(self, host, port, client):
        super().__init__()
        self.host = host
        self.port = port
        self.client = client
    
    def run(self):
        try:
            logger.info(f"正在连接FTP服务器: {self.host}:{self.port}")
            start_time = time.time()
            result = self.client.connect()
            elapsed_time = time.time() - start_time
            
            if result:
                logger.info(f"成功连接到FTP服务器: {self.host}:{self.port} (耗时: {elapsed_time:.2f}秒)")
            else:
                logger.warning(f"连接FTP服务器失败: {self.host}:{self.port} (耗时: {elapsed_time:.2f}秒)")
            
            self.connected.emit(result)
        except socket.timeout as e:
            error_msg = f"连接超时: {str(e)}"
            logger.error(f"FTP服务器连接超时: {self.host}:{self.port} - {error_msg}")
            self.error.emit(error_msg)
        except Exception as e:
            error_msg = f"连接异常: {str(e)}"
            logger.error(f"FTP服务器连接失败: {self.host}:{self.port} - {error_msg}")
            self.error.emit(error_msg)

class FtpOperationThread(QThread):
    # 定义信号 - 修改为支持多个参数
    completed = pyqtSignal(tuple)
    error = pyqtSignal(str)
    
    def __init__(self, operation, *args, **kwargs):
        super().__init__()
        self.operation = operation
        self.args = args
        self.kwargs = kwargs
    
    def run(self):
        try:
            result = self.operation(*self.args, **self.kwargs)
            # 将结果封装成元组发送
            self.completed.emit((result,))
        except Exception as e:
            self.error.emit(str(e))

class FtpScanThread(QThread):
    # 定义信号
    server_found = pyqtSignal(str, int)  # IP和端口
    scan_progress = pyqtSignal(int)      # 进度百分比
    scan_finished = pyqtSignal(list)     # 扫描完成，返回服务器列表
    
    def __init__(self, port=2121, timeout=0.5):
        super().__init__()
        self.port = port
        self.timeout = timeout
        self.running = True
    
    def run(self):
        servers = []
        
        try:
            # 获取本地IP和子网
            local_ip = self.get_local_ip()
            subnet = self.get_subnet(local_ip)
            
            # 计算子网中的所有IP
            ip_list = list(ipaddress.ip_network(subnet, strict=False).hosts())
            total_ips = len(ip_list)
            
            # 使用线程池进行并行扫描
            with ThreadPoolExecutor(max_workers=20) as executor:
                futures = []
                for ip in ip_list:
                    if not self.running:
                        break
                    futures.append(executor.submit(self.scan_ip, str(ip)))
                
                # 收集结果
                for i, future in enumerate(futures):
                    if not self.running:
                        break
                    result = future.result()
                    if result:
                        ip, port = result
                        servers.append((ip, port))
                        self.server_found.emit(ip, port)
                    
                    # 更新进度
                    progress = int((i + 1) / total_ips * 100)
                    self.scan_progress.emit(progress)
                    time.sleep(0.01)  # 防止UI更新过快
        except Exception as e:
            print(f"扫描错误: {str(e)}")
        
        self.scan_finished.emit(servers)
    
    def scan_ip(self, ip):
        """扫描单个IP地址的FTP端口"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(self.timeout)
            result = sock.connect_ex((ip, self.port))
            sock.close()
            
            # 如果端口开放，尝试验证是否为FTP服务
            if result == 0:
                # 尝试简单的FTP协议验证
                try:
                    verify_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    verify_sock.settimeout(self.timeout)
                    verify_sock.connect((ip, self.port))
                    # 接收FTP欢迎信息
                    data = verify_sock.recv(1024)
                    verify_sock.close()
                    
                    # 检查是否包含FTP响应
                    if data.startswith(b'220'):
                        return (ip, self.port)
                except:
                    # 如果验证失败，但端口开放，也视为可能的服务器
                    return (ip, self.port)
        except:
            pass
        return None
    
    def get_local_ip(self):
        """获取本地IP地址"""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(('8.8.8.8', 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return '127.0.0.1'
    
    def get_subnet(self, ip):
        """根据IP地址获取子网"""
        try:
            # 简单地获取/24子网，实际应用中可能需要更复杂的逻辑
            ip_parts = ip.split('.')
            subnet = f"{ip_parts[0]}.{ip_parts[1]}.{ip_parts[2]}.0/24"
            return subnet
        except:
            return '192.168.1.0/24'
    
    def stop(self):
        """停止扫描"""
        self.running = False
        self.wait()

class MiniFtpApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.server = None
        self.client = None
        self.server_thread = None
        self.scan_thread = None
        self.connection_thread = None
        self.operation_thread = None
        self.config = None
        # 初始化防火墙状态 - 必须在init_ui之前初始化
        self.is_windows = platform.system() == 'Windows'
        # 加载配置文件
        self.load_config()
        # 初始化UI
        self.init_ui()
        # 应用配置
        self.apply_config()
        
    def get_resource_path(self, relative_path):
        """获取资源文件的绝对路径，支持开发和打包环境"""
        # 对于配置文件，始终使用当前工作目录
        if relative_path == 'config.ini':
            return os.path.join(os.getcwd(), 'config.ini')
            
        # 首先检查当前工作目录中是否存在该文件
        current_dir_path = os.path.join(os.getcwd(), relative_path)
        if os.path.exists(current_dir_path):
            return current_dir_path
            
        # 如果当前目录不存在，则使用原始路径逻辑
        if getattr(sys, 'frozen', False):
            # 打包后的环境，使用MEIPASS
            return os.path.join(BASE_DIR, relative_path)
        else:
            # 开发环境
            return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), relative_path)
    
    def load_config(self):
        """加载配置文件"""
        self.config = configparser.ConfigParser()
        # 始终使用当前工作目录的配置文件路径
        config_path = os.path.join(os.getcwd(), 'config.ini')
        
        # 检查配置文件是否存在
        if os.path.exists(config_path):
            # 使用UTF-8编码读取配置文件
            try:
                self.config.read(config_path, encoding='utf-8')
                logger.info(f"成功读取配置文件: {config_path}")
            except UnicodeDecodeError:
                logger.warning(f"无法使用UTF-8解码配置文件: {config_path}，尝试使用默认编码")
                # 如果UTF-8解码失败，使用默认编码再次尝试
                self.config.read(config_path)
        else:
            # 如果当前目录没有配置文件，记录日志
            logger.info(f"当前目录没有配置文件，将创建新的配置文件: {config_path}")
            # 强制设置默认配置，不读取打包资源中的配置文件
            # 如果配置文件不存在，使用默认配置
            self.config['App'] = {
                'app_name': '迷你局域网FTP工具',
                'version': '1.0.0'
            }
            self.config['UI'] = {
                'theme': 'modern',
                'background_image': 'data/images/default_background.png',  # 修改为PNG格式
                'show_background': 'true',
                'background_opacity': '0.2'
            }
            self.config['FTP'] = {
                'default_port': '2121',
                'default_username': 'anonymous',
                'default_password': ''
            }
            self.config['Scan'] = {
                'scan_timeout': '10',
                'scan_threads': '10'
            }
            self.config['Paths'] = {
                'icon_path': 'data/icons/ftp_app_icon.png',  # 修改为PNG格式
                'default_download_path': 'downloads',
                'default_share_dir': 'ftp_mini_file'  # 默认共享目录
            }
            
            # 创建默认配置文件
            try:
                # 配置文件保存在当前工作目录
                config_path = os.path.join(os.getcwd(), 'config.ini')
                
                with open(config_path, 'w') as configfile:
                    self.config.write(configfile)
                logger.info(f"已创建默认配置文件: {config_path}")
            except Exception as e:
                logger.error(f"创建配置文件失败: {str(e)}")
    
    def apply_config(self):
        """应用配置到UI"""
        """应用配置到应用程序"""
        try:
            # 设置窗口标题
            if 'App' in self.config and 'app_name' in self.config['App']:
                self.setWindowTitle(self.config['App']['app_name'])
            
            # 设置默认共享目录
            if hasattr(self, 'server_dir_edit') and 'Paths' in self.config and 'default_share_dir' in self.config['Paths']:
                default_share_path = os.path.join(os.getcwd(), self.config['Paths']['default_share_dir'])
                if os.path.exists(default_share_path):
                    self.server_dir_edit.setText(default_share_path)
            
            # 设置应用图标
            if 'Paths' in self.config and 'icon_path' in self.config['Paths']:
                icon_path = self.config['Paths']['icon_path']
                # 使用get_resource_path方法获取资源路径
                full_icon_path = self.get_resource_path(icon_path)
                
                # 设置窗口图标
                if os.path.exists(full_icon_path):
                    self.setWindowIcon(QIcon(full_icon_path))
            
            # 设置背景图片
            if 'UI' in self.config:
                # 获取背景图片路径
                if 'background_image' in self.config['UI']:
                    bg_path = self.config['UI']['background_image']
                    # 使用get_resource_path方法获取资源路径
                    full_bg_path = self.get_resource_path(bg_path)
                    
                    # 加载背景图片
                    if os.path.exists(full_bg_path):
                        self.background_image = QPixmap(full_bg_path)
                
                # 设置是否显示背景
                if 'show_background' in self.config['UI']:
                    self.show_background = self.config['UI']['show_background'].lower() == 'true'
                
                # 设置背景透明度
                if 'background_opacity' in self.config['UI']:
                    try:
                        opacity = float(self.config['UI']['background_opacity'])
                        # 确保透明度在0-1之间
                        self.background_opacity = max(0.0, min(1.0, opacity))
                    except ValueError:
                        self.background_opacity = 0.2  # 默认值
            
            # 更新界面
            self.update()
        except Exception as e:
            logger.error(f"应用配置失败: {str(e)}")
    
    def init_ui(self):
        # 设置应用程序的窗口标题和几何尺寸
        self.setWindowTitle('迷你局域网FTP工具')
        self.setGeometry(100, 100, 1000, 650)
        
        # 设置现代风格
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f0f0f0;
            }
            QTabWidget {
                background-color: #ffffff;
                border-radius: 8px;
                margin: 10px;
            }
            QTabBar::tab {
                background-color: #e0e0e0;
                color: #333333;
                padding: 8px 20px;
                border-top-left-radius: 5px;
                border-top-right-radius: 5px;
                margin-right: 2px;
                font-weight: 500;
            }
            QTabBar::tab:selected {
                background-color: #ffffff;
                color: #4a6fa5;
                border-bottom: 2px solid #4a6fa5;
            }
            QPushButton {
                background-color: #4a6fa5;
                color: white;
                border: none;
                padding: 6px 16px;
                border-radius: 4px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #5b7eb8;
            }
            QPushButton:pressed {
                background-color: #3a5a85;
            }
            QPushButton:disabled {
                background-color: #cccccc;
                color: #666666;
            }
            QLineEdit {
                padding: 6px 10px;
                border: 1px solid #cccccc;
                border-radius: 4px;
                background-color: #ffffff;
            }
            QLineEdit:focus {
                border: 1px solid #4a6fa5;
                background-color: #f8f9fa;
            }
            QListWidget {
                border: 1px solid #e0e0e0;
                border-radius: 4px;
                background-color: #ffffff;
                alternate-background-color: #f8f9fa;
            }
            QListWidget::item {
                padding: 6px 10px;
            }
            QListWidget::item:selected {
                background-color: #4a6fa5;
                color: white;
            }
            QLabel {
                color: #333333;
                font-weight: 400;
            }
            QSplitter::handle:horizontal {
                background-color: #e0e0e0;
                width: 6px;
                margin: 0 1px;
                border-radius: 3px;
            }
            QSplitter::handle:horizontal:hover {
                background-color: #4a6fa5;
            }
            QGroupBox {
                background-color: #f8f9fa;
                border: 1px solid #e0e0e0;
                border-radius: 6px;
                margin: 8px 0;
            }
            QGroupBox::title {
                color: #4a6fa5;
                font-weight: 500;
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding-left: 10px;
                padding-right: 10px;
            }
            QCheckBox {
                color: #333333;
                padding: 4px 0;
            }
            QComboBox {
                padding: 6px 10px;
                border: 1px solid #cccccc;
                border-radius: 4px;
                background-color: #ffffff;
            }
            QComboBox:focus {
                border: 1px solid #4a6fa5;
            }
        """)
        
        # 创建选项卡
        self.tabs = QTabWidget()
        self.tabs.setTabPosition(QTabWidget.North)
        self.tabs.setDocumentMode(True)
        self.tabs.setUsesScrollButtons(True)
        
        self.server_tab = QWidget()
        self.client_tab = QWidget()
        self.settings_tab = QWidget()
        
        self.tabs.addTab(self.server_tab, "服务端")
        self.tabs.addTab(self.client_tab, "客户端")
        self.tabs.addTab(self.settings_tab, "设置")
        
        # 设置选项卡布局
        self.setup_server_tab()
        self.setup_client_tab()
        self.setup_settings_tab()
        
        self.setCentralWidget(self.tabs)
        
        # 初始化背景图片相关属性
        self.background_image = None
        self.background_opacity = 0.2
        self.show_background = True
        
    def setup_server_tab(self):
        layout = QVBoxLayout(self.server_tab)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        # 服务器控制区域
        control_frame = QFrame()
        control_frame.setFrameShape(QFrame.StyledPanel)
        control_frame.setStyleSheet("QFrame { background-color: #f8f9fa; border-radius: 6px; border: 1px solid #e0e0e0; }")
        control_layout = QHBoxLayout(control_frame)
        control_layout.setContentsMargins(15, 15, 15, 15)
        control_layout.setSpacing(12)
        
        self.server_dir_edit = QLineEdit()
        self.server_dir_edit.setPlaceholderText("共享目录")
        self.server_dir_edit.setMinimumHeight(30)
        
        # 设置默认共享目录路径
        default_share_dir = os.path.join(os.getcwd(), 'ftp_mini_file')
        self.server_dir_edit.setText(default_share_dir)
        self.select_dir_btn = QPushButton("选择目录")
        self.select_dir_btn.setMinimumHeight(30)
        self.select_dir_btn.clicked.connect(self.select_server_directory)
        
        self.port_edit = QLineEdit("2121")
        self.port_edit.setPlaceholderText("端口")
        self.port_edit.setMaximumWidth(100)
        self.port_edit.setMinimumHeight(30)
        
        self.start_server_btn = QPushButton("启动服务")
        self.start_server_btn.setMinimumHeight(30)
        self.start_server_btn.setStyleSheet("QPushButton { background-color: #28a745; } QPushButton:hover { background-color: #34ce57; } QPushButton:pressed { background-color: #1e7e34; }")
        self.start_server_btn.clicked.connect(self.toggle_server)
        
        control_layout.addWidget(QLabel("共享目录:"))
        control_layout.addWidget(self.server_dir_edit)
        control_layout.addWidget(self.select_dir_btn)
        control_layout.addWidget(QLabel("端口:"))
        control_layout.addWidget(self.port_edit)
        control_layout.addWidget(self.start_server_btn)
        
        # 状态显示
        status_frame = QFrame()
        status_frame.setFrameShape(QFrame.StyledPanel)
        status_frame.setStyleSheet("QFrame { background-color: #f8f9fa; border-radius: 6px; border: 1px solid #e0e0e0; }")
        status_layout = QHBoxLayout(status_frame)
        status_layout.setContentsMargins(15, 10, 15, 10)
        
        status_label = QLabel("服务器状态:")
        status_label.setStyleSheet("font-weight: 600;")
        
        self.status_label = QLabel("服务器未启动")
        self.status_label.setStyleSheet("color: #dc3545; font-weight: 500;")
        
        status_layout.addWidget(status_label)
        status_layout.addWidget(self.status_label)
        status_layout.addStretch()
        
        # 日志显示
        log_label = QLabel("连接日志:")
        log_label.setStyleSheet("font-weight: 600;")
        
        self.log_list = QListWidget()
        self.log_list.setStyleSheet("QListWidget { border: 1px solid #e0e0e0; border-radius: 6px; }")
        
        layout.addWidget(control_frame)
        layout.addWidget(status_frame)
        layout.addWidget(log_label)
        layout.addWidget(self.log_list, 1)  # 占用剩余空间
        
    def setup_settings_tab(self):
        layout = QVBoxLayout(self.settings_tab)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        # 创建滚动区域
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        scroll_layout.setSpacing(15)
        
        # 防火墙设置组
        firewall_group = QGroupBox("防火墙设置")
        firewall_layout = QVBoxLayout(firewall_group)
        
        # 防火墙状态检查
        firewall_status_layout = QHBoxLayout()
        self.firewall_status_label = QLabel("防火墙状态: ")
        self.firewall_status_value = QLabel("未知")
        self.check_firewall_btn = QPushButton("检查状态")
        self.check_firewall_btn.clicked.connect(self.check_firewall_status)
        
        firewall_status_layout.addWidget(self.firewall_status_label)
        firewall_status_layout.addWidget(self.firewall_status_value)
        firewall_status_layout.addStretch()
        firewall_status_layout.addWidget(self.check_firewall_btn)
        
        # 防火墙控制
        firewall_control_layout = QHBoxLayout()
        self.disable_firewall_btn = QPushButton("关闭防火墙")
        self.disable_firewall_btn.clicked.connect(self.disable_firewall)
        self.enable_firewall_btn = QPushButton("开启防火墙")
        self.enable_firewall_btn.clicked.connect(self.enable_firewall)
        
        firewall_control_layout.addWidget(self.disable_firewall_btn)
        firewall_control_layout.addWidget(self.enable_firewall_btn)
        
        # 防火墙提示
        firewall_note = QLabel("注意：修改防火墙设置可能需要管理员权限")
        firewall_note.setStyleSheet("color: #666666; font-size: 12px;")
        
        firewall_layout.addLayout(firewall_status_layout)
        firewall_layout.addLayout(firewall_control_layout)
        firewall_layout.addWidget(firewall_note)
        
        # 配置文件设置组
        config_group = QGroupBox("应用配置")
        config_layout = QFormLayout(config_group)
        
        # 应用名称
        self.app_name_edit = QLineEdit()
        if 'App' in self.config and 'app_name' in self.config['App']:
            self.app_name_edit.setText(self.config['App']['app_name'])
        
        # 调试模式
        self.debug_checkbox = QCheckBox()
        if 'App' in self.config and 'debug' in self.config['App']:
            self.debug_checkbox.setChecked(self.config['App']['debug'].lower() == 'true')
        
        # 默认端口
        self.default_port_edit = QLineEdit()
        if 'FTP' in self.config and 'default_port' in self.config['FTP']:
            self.default_port_edit.setText(self.config['FTP']['default_port'])
        
        # 默认用户名
        self.default_username_edit = QLineEdit()
        if 'FTP' in self.config and 'default_username' in self.config['FTP']:
            self.default_username_edit.setText(self.config['FTP']['default_username'])
        
        # 默认密码
        self.default_password_edit = QLineEdit()
        self.default_password_edit.setEchoMode(QLineEdit.Password)
        if 'FTP' in self.config and 'default_password' in self.config['FTP']:
            self.default_password_edit.setText(self.config['FTP']['default_password'])
        
        # UI主题
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["modern", "light", "dark"])
        if 'UI' in self.config and 'theme' in self.config['UI']:
            theme = self.config['UI']['theme']
            if theme in ["modern", "light", "dark"]:
                self.theme_combo.setCurrentText(theme)
        
        # 显示背景
        self.show_bg_checkbox = QCheckBox()
        if 'UI' in self.config and 'show_background' in self.config['UI']:
            self.show_bg_checkbox.setChecked(self.config['UI']['show_background'].lower() == 'true')
        
        # 背景透明度
        self.bg_opacity_edit = QLineEdit()
        if 'UI' in self.config and 'background_opacity' in self.config['UI']:
            self.bg_opacity_edit.setText(self.config['UI']['background_opacity'])
        
        # 添加到表单布局
        config_layout.addRow("应用名称:", self.app_name_edit)
        config_layout.addRow("调试模式:", self.debug_checkbox)
        config_layout.addRow("默认端口:", self.default_port_edit)
        config_layout.addRow("默认用户名:", self.default_username_edit)
        config_layout.addRow("默认密码:", self.default_password_edit)
        config_layout.addRow("UI主题:", self.theme_combo)
        config_layout.addRow("显示背景:", self.show_bg_checkbox)
        config_layout.addRow("背景透明度 (0-1):", self.bg_opacity_edit)
        
        # 保存按钮
        save_layout = QHBoxLayout()
        self.save_config_btn = QPushButton("保存配置")
        self.save_config_btn.clicked.connect(self.save_config)
        self.reset_config_btn = QPushButton("重置配置")
        self.reset_config_btn.clicked.connect(self.reset_config)
        
        save_layout.addWidget(self.save_config_btn)
        save_layout.addWidget(self.reset_config_btn)
        
        # 添加到滚动布局
        scroll_layout.addWidget(firewall_group)
        scroll_layout.addWidget(config_group)
        scroll_layout.addLayout(save_layout)
        scroll_layout.addStretch()
        
        # 设置滚动区域
        scroll_area.setWidget(scroll_widget)
        layout.addWidget(scroll_area)
        
        # 初始检查防火墙状态
        if self.is_windows:
            self.check_firewall_status()
    
    def setup_client_tab(self):
        layout = QVBoxLayout(self.client_tab)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        # 连接区域
        connect_frame = QFrame()
        connect_frame.setFrameShape(QFrame.StyledPanel)
        connect_frame.setStyleSheet("QFrame { background-color: #f8f9fa; border-radius: 6px; border: 1px solid #e0e0e0; }")
        connect_layout = QHBoxLayout(connect_frame)
        connect_layout.setContentsMargins(15, 15, 15, 15)
        connect_layout.setSpacing(12)
        
        self.host_edit = QLineEdit("127.0.0.1")
        self.host_edit.setPlaceholderText("服务器地址")
        self.host_edit.setMaximumWidth(150)
        self.host_edit.setMinimumHeight(30)
        
        self.client_port_edit = QLineEdit("2121")
        self.client_port_edit.setPlaceholderText("端口")
        self.client_port_edit.setMaximumWidth(100)
        self.client_port_edit.setMinimumHeight(30)
        
        self.connect_btn = QPushButton("连接")
        self.connect_btn.setMinimumHeight(30)
        self.connect_btn.setStyleSheet("QPushButton { background-color: #17a2b8; } QPushButton:hover { background-color: #1ab6cf; } QPushButton:pressed { background-color: #138496; }")
        self.connect_btn.clicked.connect(self.toggle_connection)
        
        self.scan_btn = QPushButton("扫描服务器")
        self.scan_btn.setMinimumHeight(30)
        self.scan_btn.setStyleSheet("QPushButton { background-color: #6f42c1; } QPushButton:hover { background-color: #805ad5; } QPushButton:pressed { background-color: #593396; }")
        self.scan_btn.clicked.connect(self.scan_ftp_servers)
        
        # 连接状态显示
        self.connection_status_label = QLabel("未连接")
        self.connection_status_label.setMinimumHeight(30)
        self.connection_status_label.setStyleSheet("QLabel { color: #dc3545; font-weight: bold; padding: 5px; background-color: #f8d7da; border-radius: 4px; }")
        
        connect_layout.addWidget(QLabel("服务器:"))
        connect_layout.addWidget(self.host_edit)
        connect_layout.addWidget(QLabel("端口:"))
        connect_layout.addWidget(self.client_port_edit)
        connect_layout.addWidget(self.connect_btn)
        connect_layout.addWidget(self.scan_btn)
        connect_layout.addWidget(QLabel("连接状态:"))
        connect_layout.addWidget(self.connection_status_label)
        connect_layout.addStretch()
        
        # 扫描结果显示区域
        scan_frame = QFrame()
        scan_frame.setFrameShape(QFrame.StyledPanel)
        scan_frame.setStyleSheet("QFrame { background-color: #f8f9fa; border-radius: 6px; border: 1px solid #e0e0e0; }")
        scan_result_layout = QVBoxLayout(scan_frame)
        scan_result_layout.setContentsMargins(15, 15, 15, 15)
        scan_result_layout.setSpacing(10)
        
        scan_label = QLabel("局域网FTP服务器列表:")
        scan_label.setStyleSheet("font-weight: 600;")
        
        self.server_list = QListWidget()
        self.server_list.setStyleSheet("QListWidget { border: 1px solid #e0e0e0; border-radius: 4px; }")
        self.server_list.setMaximumHeight(120)
        self.server_list.itemDoubleClicked.connect(self.on_server_item_double_clicked)
        
        scan_result_layout.addWidget(scan_label)
        scan_result_layout.addWidget(self.server_list)
        
        # 文件浏览区域
        file_frame = QFrame()
        file_frame.setFrameShape(QFrame.StyledPanel)
        file_frame.setStyleSheet("QFrame { background-color: #f8f9fa; border-radius: 6px; border: 1px solid #e0e0e0; }")
        file_layout = QVBoxLayout(file_frame)
        file_layout.setContentsMargins(15, 15, 15, 15)
        file_layout.setSpacing(10)
        
        splitter = QSplitter(Qt.Horizontal)
        
        # 本地文件列表
        local_widget = QWidget()
        local_layout = QVBoxLayout(local_widget)
        local_layout.setContentsMargins(0, 0, 0, 0)
        local_layout.setSpacing(8)
        
        local_title = QLabel("本地文件:")
        local_title.setStyleSheet("font-weight: 600;")
        local_layout.addWidget(local_title)
        
        local_path_layout = QHBoxLayout()
        local_path_layout.setSpacing(8)
        self.local_path_edit = QLineEdit()
        self.local_path_edit.setText(os.getcwd())
        self.local_path_edit.setMinimumHeight(28)
        select_local_btn = QPushButton("选择")
        select_local_btn.setMinimumHeight(28)
        select_local_btn.clicked.connect(self.select_local_directory)
        local_path_layout.addWidget(self.local_path_edit)
        local_path_layout.addWidget(select_local_btn)
        
        local_layout.addLayout(local_path_layout)
        self.local_file_list = QListWidget()
        self.local_file_list.setStyleSheet("QListWidget { border: 1px solid #e0e0e0; border-radius: 4px; }")
        self.local_file_list.itemDoubleClicked.connect(self.on_local_item_double_clicked)
        local_layout.addWidget(self.local_file_list, 1)
        
        # 远程文件列表
        remote_widget = QWidget()
        remote_layout = QVBoxLayout(remote_widget)
        remote_layout.setContentsMargins(0, 0, 0, 0)
        remote_layout.setSpacing(8)
        
        remote_title = QLabel("远程文件:")
        remote_title.setStyleSheet("font-weight: 600;")
        remote_layout.addWidget(remote_title)
        
        remote_path_layout = QHBoxLayout()
        remote_path_layout.setSpacing(8)
        self.remote_path_edit = QLineEdit()
        self.remote_path_edit.setMinimumHeight(28)
        self.remote_path_edit.setEnabled(False)
        self.remote_path_edit.setStyleSheet("background-color: #e9ecef;")
        remote_path_layout.addWidget(self.remote_path_edit)
        
        remote_layout.addLayout(remote_path_layout)
        self.remote_file_list = QListWidget()
        self.remote_file_list.setStyleSheet("QListWidget { border: 1px solid #e0e0e0; border-radius: 4px; }")
        self.remote_file_list.itemDoubleClicked.connect(self.on_remote_item_double_clicked)
        remote_layout.addWidget(self.remote_file_list, 1)
        
        splitter.addWidget(local_widget)
        splitter.addWidget(remote_widget)
        splitter.setSizes([300, 300])  # 设置初始分割比例
        
        file_layout.addWidget(splitter, 1)
        
        # 传输按钮
        transfer_frame = QFrame()
        transfer_frame.setFrameShape(QFrame.StyledPanel)
        transfer_frame.setStyleSheet("QFrame { background-color: #f8f9fa; border-radius: 6px; border: 1px solid #e0e0e0; }")
        transfer_layout = QHBoxLayout(transfer_frame)
        transfer_layout.setContentsMargins(15, 15, 15, 15)
        transfer_layout.setSpacing(12)
        
        self.upload_btn = QPushButton("上传")
        self.upload_btn.setMinimumHeight(30)
        self.upload_btn.setStyleSheet("QPushButton { background-color: #28a745; } QPushButton:hover { background-color: #34ce57; } QPushButton:pressed { background-color: #1e7e34; } QPushButton:disabled { background-color: #cccccc; }")
        self.upload_btn.clicked.connect(self.upload_file)
        self.upload_btn.setEnabled(False)
        
        self.download_btn = QPushButton("下载")
        self.download_btn.setMinimumHeight(30)
        self.download_btn.setStyleSheet("QPushButton { background-color: #17a2b8; } QPushButton:hover { background-color: #1ab6cf; } QPushButton:pressed { background-color: #138496; } QPushButton:disabled { background-color: #cccccc; }")
        self.download_btn.clicked.connect(self.download_file)
        self.download_btn.setEnabled(False)
        
        transfer_layout.addStretch()
        transfer_layout.addWidget(self.upload_btn)
        transfer_layout.addWidget(self.download_btn)
        transfer_layout.addStretch()
        
        layout.addWidget(connect_frame)
        layout.addWidget(scan_frame)
        layout.addWidget(file_frame, 1)  # 占用剩余空间
        layout.addWidget(transfer_frame)
        
        # 初始加载本地文件
        self.load_local_files()
    
    def paintEvent(self, event):
        """重写paintEvent方法来绘制背景图片"""
        super().paintEvent(event)
        
        if self.background_image and self.show_background:
            painter = QPainter(self)
            painter.setOpacity(self.background_opacity)
            
            # 获取窗口大小
            rect = self.rect()
            # 绘制背景图片，保持比例
            scaled_pixmap = self.background_image.scaled(
                rect.size(), 
                Qt.KeepAspectRatio, 
                Qt.SmoothTransformation
            )
            
            # 居中显示
            x = (rect.width() - scaled_pixmap.width()) // 2
            y = (rect.height() - scaled_pixmap.height()) // 2
            painter.drawPixmap(x, y, scaled_pixmap)
            painter.end()
        
    def select_server_directory(self):
        directory = QFileDialog.getExistingDirectory(self, "选择共享目录")
        if directory:
            self.server_dir_edit.setText(directory)
    
    def select_local_directory(self):
        directory = QFileDialog.getExistingDirectory(self, "选择本地目录")
        if directory:
            self.local_path_edit.setText(directory)
            self.load_local_files()
    
    def load_local_files(self):
        path = self.local_path_edit.text()
        try:
            self.local_file_list.clear()
            # 添加父目录
            if os.path.dirname(path) != path:
                self.local_file_list.addItem("../")
            
            items = os.listdir(path)
            for item in items:
                full_path = os.path.join(path, item)
                if os.path.isdir(full_path):
                    self.local_file_list.addItem(f"[目录] {item}")
                else:
                    size = os.path.getsize(full_path)
                    self.local_file_list.addItem(f"{item} ({self.format_size(size)})")
        except Exception as e:
            QMessageBox.warning(self, "错误", f"加载本地文件失败: {str(e)}")
    
    def format_size(self, size_bytes):
        # 简单的文件大小格式化
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.2f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.2f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"
    
    def toggle_server(self):
        if self.server_thread and self.server_thread.isRunning():
            # 停止服务器
            self.server.stop()
            self.server_thread.quit()
            self.server_thread.wait()
            self.start_server_btn.setText("启动服务")
            self.status_label.setText("服务器已停止")
            self.log_list.addItem("服务器已停止")
        else:
            # 启动服务器
            directory = self.server_dir_edit.text()
            if not directory or not os.path.isdir(directory):
                QMessageBox.warning(self, "错误", "请选择有效的共享目录")
                return
            
            try:
                port = int(self.port_edit.text())
            except ValueError:
                QMessageBox.warning(self, "错误", "请输入有效的端口号")
                return
            
            self.server = FtpServer(directory, port)
            self.server_thread = QThread()
            self.server.moveToThread(self.server_thread)
            self.server_thread.started.connect(self.server.start)
            self.server.log_signal.connect(self.add_log)
            self.server.status_signal.connect(self.update_server_status)
            self.server_thread.start()
            
            self.start_server_btn.setText("停止服务")
            self.status_label.setText(f"服务器启动中... 端口: {port}")
            self.log_list.addItem(f"服务器启动中... 地址: {self.get_local_ip()} 端口: {port}")
    
    def toggle_connection(self):
        if self.client and self.client.connected:
            # 断开连接
            logger.info(f"正在断开FTP服务器连接")
            self.client.disconnect()
            self.client = None
            self.connect_btn.setText("连接")
            self.remote_file_list.clear()
            self.remote_path_edit.clear()
            self.upload_btn.setEnabled(False)
            self.download_btn.setEnabled(False)
            # 更新连接状态显示
            self.connection_status_label.setText("未连接")
            self.connection_status_label.setStyleSheet("QLabel { color: #dc3545; font-weight: bold; padding: 5px; background-color: #f8d7da; border-radius: 4px; }")
            logger.info(f"已断开FTP服务器连接")
            # 确保线程已经停止
            if self.connection_thread:
                self.connection_thread.wait()
                self.connection_thread = None
            if self.operation_thread:
                self.operation_thread.wait()
                self.operation_thread = None
        else:
            # 连接服务器
            host = self.host_edit.text()
            try:
                port = int(self.client_port_edit.text())
            except ValueError:
                QMessageBox.warning(self, "错误", "请输入有效的端口号")
                return
            
            # 禁用连接按钮，防止重复点击
            self.connect_btn.setEnabled(False)
            self.connect_btn.setText("连接中...")
            # 更新连接状态
            self.connection_status_label.setText("连接中...")
            self.connection_status_label.setStyleSheet("QLabel { color: #ffc107; font-weight: bold; padding: 5px; background-color: #fff3cd; border-radius: 4px; }")
            
            # 创建FTP客户端
            self.client = FtpClient(host, port)
            
            # 创建并启动连接线程
            self.connection_thread = FtpConnectionThread(host, port, self.client)
            self.connection_thread.connected.connect(self.on_connection_established)
            self.connection_thread.error.connect(self.on_connection_error)
            self.connection_thread.finished.connect(self.on_connection_thread_finished)
            self.connection_thread.start()
    
    def on_connection_established(self, success):
        if success:
            self.connect_btn.setText("断开")
            self.remote_path_edit.setText("/")
            # 更新连接状态显示
            self.connection_status_label.setText("已连接")
            self.connection_status_label.setStyleSheet("QLabel { color: #28a745; font-weight: bold; padding: 5px; background-color: #d4edda; border-radius: 4px; }")
            # 在单独线程中加载远程文件列表
            self.load_remote_files_async()
        else:
            error_msg = "连接失败，请检查服务器地址和端口"
            QMessageBox.warning(self, "错误", error_msg)
            logger.error(error_msg)
            self.client = None
            # 更新连接状态
            self.connection_status_label.setText("连接失败")
            self.connection_status_label.setStyleSheet("QLabel { color: #dc3545; font-weight: bold; padding: 5px; background-color: #f8d7da; border-radius: 4px; }")
    
    def on_connection_error(self, error_msg):
        QMessageBox.warning(self, "错误", error_msg)
        self.client = None
        # 更新连接状态
        self.connection_status_label.setText("连接失败")
        self.connection_status_label.setStyleSheet("QLabel { color: #dc3545; font-weight: bold; padding: 5px; background-color: #f8d7da; border-radius: 4px; }")
        # 添加错误信息到日志显示
        self.add_log(f"连接错误: {error_msg}")
    
    def on_connection_thread_finished(self):
        # 重新启用连接按钮
        self.connect_btn.setEnabled(True)
        # 如果连接成功，按钮文本已经是"断开"，否则恢复为"连接"
        if not (self.client and self.client.connected):
            self.connect_btn.setText("连接")
            # 确保状态显示为未连接或失败
            if self.connection_status_label.text() == "连接中...":
                self.connection_status_label.setText("连接超时")
                self.connection_status_label.setStyleSheet("QLabel { color: #dc3545; font-weight: bold; padding: 5px; background-color: #f8d7da; border-radius: 4px; }")
    
    def load_remote_files_async(self):
        if not self.client or not self.client.connected:
            return
        
        # 禁用相关按钮
        self.upload_btn.setEnabled(False)
        self.download_btn.setEnabled(False)
        
        # 创建并启动操作线程
        self.operation_thread = FtpOperationThread(self.client.list_files)
        self.operation_thread.completed.connect(self.on_remote_files_loaded)
        self.operation_thread.error.connect(self.on_operation_error)
        self.operation_thread.start()
    
    def on_remote_files_loaded(self, files_data):
        # 从元组中提取文件列表
        if isinstance(files_data, tuple) and files_data:
            files = files_data[0]
        else:
            files = files_data
            
        # 清空远程文件列表
        self.remote_file_list.clear()
        
        # 添加父目录项（如果不在根目录）
        if self.client.get_current_directory() != "/":
            self.remote_file_list.addItem("../")
        
        if not files:
            # 显示空目录提示
            self.remote_file_list.addItem("[空目录]")
            logger.info(f"远程目录为空: {self.client.get_current_directory()}")
        else:
            # 记录文件数量
            logger.info(f"成功加载远程文件列表，共 {len(files)} 个项目")
            for file_info in files:
                if file_info["type"] == "dir":
                    self.remote_file_list.addItem(f"[目录] {file_info['name']}")
                else:
                    self.remote_file_list.addItem(f"{file_info['name']} ({self.format_size(file_info['size'])})")
        
        # 更新远程路径显示
        self.remote_path_edit.setText(self.client.get_current_directory())
        
        # 启用相关按钮
        self.upload_btn.setEnabled(True)
        self.download_btn.setEnabled(True)
    
    def on_operation_error(self, error_msg):
        QMessageBox.warning(self, "错误", f"操作失败: {error_msg}")
        # 如果是连接丢失，断开连接
        if self.client and not self.client.connected:
            self.toggle_connection()
        else:
            # 重新启用按钮
            if self.client and self.client.connected:
                self.upload_btn.setEnabled(True)
                self.download_btn.setEnabled(True)
    
    def load_remote_files(self):
        # 此方法现在仅用于兼容性，实际使用异步版本
        self.load_remote_files_async()
    
    def upload_file(self):
        if not self.client or not self.client.connected:
            return
        
        # 获取选中的本地文件
        selected_item = self.local_file_list.currentItem()
        if not selected_item:
            QMessageBox.warning(self, "提示", "请选择要上传的文件")
            return
        
        item_text = selected_item.text()
        # 跳过目录和父目录
        if item_text.startswith("[目录]") or item_text == "../":
            QMessageBox.warning(self, "提示", "请选择文件而非目录")
            return
        
        # 提取文件名
        file_name = item_text.split(" (")[0]
        local_path = os.path.join(self.local_path_edit.text(), file_name)
        
        if not os.path.isfile(local_path):
            QMessageBox.warning(self, "错误", "文件不存在")
            return
        
        # 禁用相关按钮
        self.upload_btn.setEnabled(False)
        self.download_btn.setEnabled(False)
        
        # 上传文件到当前远程目录
        remote_path = os.path.join(self.client.get_current_directory(), file_name).replace('\\', '/')
        
        # 创建并启动上传线程
        self.operation_thread = FtpOperationThread(
            self.client.upload_file, local_path, remote_path
        )
        self.operation_thread.completed.connect(lambda success, name=file_name: self.on_upload_completed(success, name))
        self.operation_thread.error.connect(self.on_operation_error)
        self.operation_thread.start()
    
    def on_upload_completed(self, success, file_name):
        if success:
            # 刷新远程文件列表
            self.load_remote_files_async()
            QMessageBox.information(self, "成功", f"文件上传成功: {file_name}")
        else:
            QMessageBox.warning(self, "错误", f"文件上传失败: {file_name}")
    
    def download_file(self):
        if not self.client or not self.client.connected:
            return
        
        # 获取选中的远程文件
        selected_item = self.remote_file_list.currentItem()
        if not selected_item:
            QMessageBox.warning(self, "提示", "请选择要下载的文件")
            return
        
        item_text = selected_item.text()
        # 跳过目录和父目录
        if item_text.startswith("[目录]") or item_text == "../":
            QMessageBox.warning(self, "提示", "请选择文件而非目录")
            return
        
        # 提取文件名
        file_name = item_text.split(" (")[0]
        
        # 选择保存位置
        save_path, _ = QFileDialog.getSaveFileName(
            self, "保存文件", 
            os.path.join(self.local_path_edit.text(), file_name)
        )
        
        if not save_path:
            return
        
        # 禁用相关按钮
        self.upload_btn.setEnabled(False)
        self.download_btn.setEnabled(False)
        
        # 从当前远程目录下载文件
        remote_path = os.path.join(self.client.get_current_directory(), file_name).replace('\\', '/')
        
        # 创建并启动下载线程
        self.operation_thread = FtpOperationThread(
            self.client.download_file, remote_path, save_path
        )
        self.operation_thread.completed.connect(lambda success, path=save_path: self.on_download_completed(success, path))
        self.operation_thread.error.connect(self.on_operation_error)
        self.operation_thread.start()
    
    def on_download_completed(self, success, save_path):
        # 无论成功与否，都重新启用按钮
        self.upload_btn.setEnabled(True)
        self.download_btn.setEnabled(True)
        
        if success:
            # 刷新本地文件列表
            self.load_local_files()
            file_name = os.path.basename(save_path)
            QMessageBox.information(self, "成功", f"文件下载成功: {file_name}")
        else:
            file_name = os.path.basename(save_path)
            QMessageBox.warning(self, "错误", f"文件下载失败: {file_name}")
    
    def add_log(self, message):
        self.log_list.addItem(f"{time.strftime('%H:%M:%S')} - {message}")
        self.log_list.scrollToBottom()
        # 同时记录到日志文件
        logger.info(message)
    
    def on_local_item_double_clicked(self, item):
        item_text = item.text()
        current_path = self.local_path_edit.text()
        
        if item_text == "../":
            # 进入父目录
            new_path = os.path.dirname(current_path)
            if new_path != current_path:  # 防止已经是根目录
                self.local_path_edit.setText(new_path)
                self.load_local_files()
        elif item_text.startswith("[目录]"):
            # 进入子目录
            dir_name = item_text[5:].strip()  # 去掉 [目录] 前缀
            new_path = os.path.join(current_path, dir_name)
            if os.path.isdir(new_path):
                self.local_path_edit.setText(new_path)
                self.load_local_files()
    
    def on_remote_item_double_clicked(self, item):
        if not self.client or not self.client.connected:
            return
        
        item_text = item.text()
        
        try:
            if item_text == "../":
                # 进入父目录
                self.client.change_directory("../")
                self.load_remote_files()
            elif item_text.startswith("[目录]"):
                # 进入子目录
                dir_name = item_text[5:].strip()  # 去掉 [目录] 前缀
                self.client.change_directory(dir_name)
                self.load_remote_files()
        except Exception as e:
            QMessageBox.warning(self, "错误", f"切换目录失败: {str(e)}")
    
    def update_server_status(self, status):
        self.status_label.setText(status)
    
    def get_local_ip(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return "127.0.0.1"
    
    def scan_ftp_servers(self):
        """开始扫描局域网内的FTP服务器"""
        # 如果正在扫描，先停止
        if self.scan_thread and self.scan_thread.isRunning():
            self.scan_thread.stop()
            self.scan_btn.setText("扫描服务器")
            return
        
        # 清空服务器列表
        self.server_list.clear()
        
        # 获取端口号
        try:
            port = int(self.client_port_edit.text())
        except ValueError:
            port = 2121
        
        # 禁用扫描按钮
        self.scan_btn.setText("扫描中...")
        self.scan_btn.setEnabled(False)
        
        # 创建并启动扫描线程
        self.scan_thread = FtpScanThread(port=port)
        self.scan_thread.server_found.connect(self.on_server_found)
        self.scan_thread.scan_progress.connect(self.on_scan_progress)
        self.scan_thread.scan_finished.connect(self.on_scan_finished)
        self.scan_thread.finished.connect(self.on_scan_thread_finished)
        self.scan_thread.start()
    
    def on_server_found(self, ip, port):
        """当发现FTP服务器时更新列表"""
        # 检查是否已存在
        for i in range(self.server_list.count()):
            if ip in self.server_list.item(i).text():
                return
        
        # 添加到列表
        self.server_list.addItem(f"FTP服务器: {ip}:{port}")
    
    def on_scan_progress(self, progress):
        """更新扫描进度（可以在这里添加进度条等UI元素）"""
        # 简单地更新按钮文本显示进度
        self.scan_btn.setText(f"扫描中... {progress}%")
    
    def on_scan_finished(self, servers):
        """扫描完成后的处理"""
        if not servers:
            self.server_list.addItem("未发现FTP服务器")
    
    def on_scan_thread_finished(self):
        """扫描线程结束后的处理"""
        self.scan_btn.setText("扫描服务器")
        self.scan_btn.setEnabled(True)
        self.scan_thread = None
    
    def check_firewall_status(self):
        """检查Windows防火墙状态"""
        # 导入需要的模块
        from PyQt5.QtWidgets import QApplication
        
        if not self.is_windows:
            self.firewall_status_value.setText("仅支持Windows系统")
            self.firewall_status_value.setStyleSheet("color: #ff6b6b;")
            # 确保UI更新
            QApplication.processEvents()
            return
        
        try:
            # 先显示检查中的状态，给用户反馈
            self.firewall_status_value.setText("检查中...")
            self.firewall_status_value.setStyleSheet("color: #6c5ce7;")
            # 立即更新UI
            QApplication.processEvents()
            
            # 使用netsh命令检查防火墙状态
            cmd = 'netsh advfirewall show allprofiles'
            # 使用更健壮的方式执行命令，设置timeout防止命令挂起
            result = subprocess.run(cmd, shell=True, capture_output=True, timeout=5)
            
            # 尝试多种编码解码输出
            stdout = ""
            for encoding in ['utf-8', 'mbcs', 'gbk', 'cp936']:
                try:
                    stdout = result.stdout.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
            
            # 确保至少有一个解码结果
            if not stdout:
                stdout = str(result.stdout)
            
            # 转换为大写以便不区分大小写匹配
            stdout_upper = stdout.upper()
            
            # 使用简单的字符串包含检查，避免正则表达式转义问题
            is_enabled = ('STATE : ON' in stdout_upper or 'STATE:ON' in stdout_upper or '状态 : 开启' in stdout or '状态:开启' in stdout)
            is_disabled = ('STATE : OFF' in stdout_upper or 'STATE:OFF' in stdout_upper or '状态 : 关闭' in stdout or '状态:关闭' in stdout)
            
            # 根据检查结果设置状态
            if is_enabled:
                self.firewall_status_value.setText("已开启")
                self.firewall_status_value.setStyleSheet("color: #4ecdc4;")
            elif is_disabled:
                self.firewall_status_value.setText("已关闭")
                self.firewall_status_value.setStyleSheet("color: #ff6b6b;")
            else:
                # 如果无法确定，尝试另一种检查方式
                # 直接检查"关闭"字符串，因为之前的编码问题可能导致正则表达式匹配失败
                if 'OFF' in stdout_upper or '关闭' in stdout_upper:
                    self.firewall_status_value.setText("已关闭")
                    self.firewall_status_value.setStyleSheet("color: #ff6b6b;")
                elif 'ON' in stdout_upper or '开启' in stdout_upper:
                    self.firewall_status_value.setText("已开启")
                    self.firewall_status_value.setStyleSheet("color: #4ecdc4;")
                else:
                    self.firewall_status_value.setText("未知")
                    self.firewall_status_value.setStyleSheet("color: #ffd93d;")
            
            # 确保UI立即更新
            self.firewall_status_value.update()
            self.firewall_status_value.repaint()
            QApplication.processEvents()
            
            # 记录日志，使用更安全的字符串处理
            safe_output = ''.join([c if ord(c) < 128 else '.' for c in stdout[:200]])
            status_text = self.firewall_status_value.text()
            logger.info(f"防火墙状态检查完成: {status_text}")
            logger.info(f"防火墙命令返回码: {result.returncode}")
            logger.debug(f"防火墙状态检查原始输出: {safe_output}")
        except subprocess.TimeoutExpired:
            self.firewall_status_value.setText("检查超时")
            self.firewall_status_value.setStyleSheet("color: #ff6b6b;")
            QApplication.processEvents()
            logger.error("检查防火墙状态超时")
        except Exception as e:
            self.firewall_status_value.setText("检查失败")
            self.firewall_status_value.setStyleSheet("color: #ff6b6b;")
            # 确保UI更新
            QApplication.processEvents()
            logger.error(f"检查防火墙状态失败: {str(e)}")
    
    def disable_firewall(self):
        """关闭Windows防火墙"""
        if not self.is_windows:
            QMessageBox.warning(self, "提示", "仅支持Windows系统")
            return
        
        try:
            # 使用netsh命令关闭防火墙（需要管理员权限）
            cmd = 'netsh advfirewall set allprofiles state off'
            
            # 显示确认对话框
            reply = QMessageBox.question(self, '确认', '关闭防火墙可能会带来安全风险，确定要关闭吗？',
                                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            
            if reply == QMessageBox.Yes:
                result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
                
                # 确保stdout和stderr不为None
                stdout = result.stdout if result.stdout else ''
                stderr = result.stderr if result.stderr else ''
                
                # 重新检查状态
                self.check_firewall_status()
                
                if 'successfully' in stdout.lower():
                    QMessageBox.information(self, "成功", "防火墙已关闭")
                    logger.info("防火墙已关闭")
                else:
                    QMessageBox.warning(self, "警告", "关闭防火墙失败，可能需要管理员权限")
                    logger.warning(f"关闭防火墙失败: {stderr}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"操作失败: {str(e)}")
            logger.error(f"关闭防火墙失败: {str(e)}")
    
    def enable_firewall(self):
        """开启Windows防火墙"""
        if not self.is_windows:
            QMessageBox.warning(self, "提示", "仅支持Windows系统")
            return
        
        try:
            # 使用netsh命令开启防火墙（需要管理员权限）
            cmd = 'netsh advfirewall set allprofiles state on'
            
            reply = QMessageBox.question(self, '确认', '确定要开启防火墙吗？',
                                        QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            
            if reply == QMessageBox.Yes:
                result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
                
                # 确保stdout和stderr不为None
                stdout = result.stdout if result.stdout else ''
                stderr = result.stderr if result.stderr else ''
                
                # 重新检查状态
                self.check_firewall_status()
                
                if 'successfully' in stdout.lower():
                    QMessageBox.information(self, "成功", "防火墙已开启")
                    logger.info("防火墙已开启")
                else:
                    QMessageBox.warning(self, "警告", "开启防火墙失败，可能需要管理员权限")
                    logger.warning(f"开启防火墙失败: {stderr}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"操作失败: {str(e)}")
            logger.error(f"开启防火墙失败: {str(e)}")
    
    def save_config(self):
        """保存配置到config.ini文件"""
        try:
            # 更新配置
            if 'App' not in self.config:
                self.config['App'] = {}
            
            self.config['App']['app_name'] = self.app_name_edit.text()
            self.config['App']['debug'] = 'true' if self.debug_checkbox.isChecked() else 'false'
            
            if 'FTP' not in self.config:
                self.config['FTP'] = {}
            
            # 验证端口号
            try:
                port = int(self.default_port_edit.text())
                if port < 1 or port > 65535:
                    raise ValueError("端口号必须在1-65535之间")
                self.config['FTP']['default_port'] = str(port)
            except ValueError as e:
                QMessageBox.warning(self, "警告", f"端口号无效: {str(e)}")
                return
            
            self.config['FTP']['default_username'] = self.default_username_edit.text()
            self.config['FTP']['default_password'] = self.default_password_edit.text()
            
            if 'UI' not in self.config:
                self.config['UI'] = {}
            
            self.config['UI']['theme'] = self.theme_combo.currentText()
            self.config['UI']['show_background'] = 'true' if self.show_bg_checkbox.isChecked() else 'false'
            
            # 验证透明度
            try:
                opacity = float(self.bg_opacity_edit.text())
                if opacity < 0 or opacity > 1:
                    raise ValueError("透明度必须在0-1之间")
                self.config['UI']['background_opacity'] = str(opacity)
            except ValueError as e:
                QMessageBox.warning(self, "警告", f"透明度无效: {str(e)}")
                return
            
            # 保存到文件
            config_path = os.path.join(os.getcwd(), 'config.ini')
            with open(config_path, 'w', encoding='utf-8') as configfile:
                self.config.write(configfile)
            
            # 应用新配置
            self.apply_config()
            
            QMessageBox.information(self, "成功", "配置已保存")
            logger.info(f"配置已保存到: {config_path}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存配置失败: {str(e)}")
            logger.error(f"保存配置失败: {str(e)}")
    
    def reset_config(self):
        """重置配置为默认值"""
        reply = QMessageBox.question(self, '确认', '确定要重置所有配置为默认值吗？',
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            try:
                # 重置UI控件
                self.app_name_edit.setText("迷你局域网FTP工具")
                self.debug_checkbox.setChecked(False)
                self.default_port_edit.setText("2121")
                self.default_username_edit.setText("anonymous")
                self.default_password_edit.setText("")
                self.theme_combo.setCurrentText("modern")
                self.show_bg_checkbox.setChecked(True)
                self.bg_opacity_edit.setText("0.2")
                
                # 重置配置对象
                self.config = configparser.ConfigParser()
                self.config['App'] = {
                    'app_name': '迷你局域网FTP工具',
                    'version': '1.0.0',
                    'debug': 'false'
                }
                self.config['UI'] = {
                    'theme': 'modern',
                    'background_image': 'data/images/default_background.png',
                    'show_background': 'true',
                    'background_opacity': '0.2'
                }
                self.config['FTP'] = {
                    'default_port': '2121',
                    'default_username': 'anonymous',
                    'default_password': ''
                }
                self.config['Scan'] = {
                    'scan_timeout': '10',
                    'scan_threads': '10'
                }
                self.config['Paths'] = {
                    'icon_path': 'data/icons/ftp_app_icon.png',
                    'default_download_path': 'downloads'
                }
                
                QMessageBox.information(self, "成功", "配置已重置，点击保存以应用更改")
                logger.info("配置已重置为默认值")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"重置配置失败: {str(e)}")
                logger.error(f"重置配置失败: {str(e)}")
    
    def on_server_item_double_clicked(self, item):
        """双击服务器列表项，自动连接到选中的服务器"""
        text = item.text()
        if "FTP服务器: " in text:
            # 提取IP和端口
            server_info = text.replace("FTP服务器: ", "")
            if ":" in server_info:
                ip, port = server_info.split(":")
                # 更新连接信息
                self.host_edit.setText(ip)
                self.client_port_edit.setText(port)
                # 如果当前已连接，先断开
                if self.client and self.client.connected:
                    self.toggle_connection()
                # 尝试连接
                self.toggle_connection()