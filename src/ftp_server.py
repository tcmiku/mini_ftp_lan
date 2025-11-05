import socket
import os
import threading
from PyQt5.QtCore import QObject, pyqtSignal
import json
import time
from src.logger import logger

class FtpServer(QObject):
    log_signal = pyqtSignal(str)
    status_signal = pyqtSignal(str)
    
    def __init__(self, root_dir, port=2121):
        super().__init__()
        self.root_dir = root_dir
        self.port = port
        self.server_socket = None
        self.clients = []
        self.running = False
    
    def start(self):
        try:
            # 创建服务器套接字
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind(("0.0.0.0", self.port))
            self.server_socket.listen(5)
            
            self.running = True
            self.status_signal.emit(f"服务器运行中 端口: {self.port}")
            log_message = f"服务器启动成功，监听端口: {self.port}"
            self.log_signal.emit(log_message)
            logger.info(log_message)
            
            # 主循环接受客户端连接
            while self.running:
                try:
                    client_socket, client_addr = self.server_socket.accept()
                    log_message = f"客户端连接: {client_addr[0]}:{client_addr[1]}"
                    self.log_signal.emit(log_message)
                    logger.info(log_message)
                    
                    # 为每个客户端创建一个线程处理
                    client_thread = threading.Thread(
                        target=self.handle_client, 
                        args=(client_socket, client_addr)
                    )
                    client_thread.daemon = True
                    client_thread.start()
                    self.clients.append((client_socket, client_thread))
                except Exception as e:
                    if self.running:  # 只有在服务器运行状态下才报错
                        log_message = f"接受连接错误: {str(e)}"
                        self.log_signal.emit(log_message)
                        logger.error(log_message)
        except Exception as e:
            log_message = f"服务器启动失败: {str(e)}"
            self.log_signal.emit(log_message)
            self.status_signal.emit(log_message)
            logger.error(log_message)
    
    def stop(self):
        self.running = False
        
        # 关闭所有客户端连接
        for client_socket, _ in self.clients:
            try:
                client_socket.close()
            except:
                pass
        
        # 关闭服务器套接字
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass
        
        self.clients.clear()
    
    def handle_client(self, client_socket, client_addr):
        current_dir = "/"
        try:
            while self.running:
                # 接收客户端命令
                data = client_socket.recv(1024).decode('utf-8')
                if not data:
                    break
                
                # 解析命令
                try:
                    command = json.loads(data)
                    cmd_type = command.get('type')
                    
                    if cmd_type == 'list':
                        # 列出目录内容
                        result = self.list_directory(current_dir)
                        self.send_response(client_socket, {'success': True, 'data': result})
                    
                    elif cmd_type == 'cd':
                        # 切换目录
                        path = command.get('path', '')
                        new_dir = self._normalize_path(current_dir, path)
                        if os.path.isdir(os.path.join(self.root_dir, new_dir.lstrip('/'))):
                            current_dir = new_dir
                            self.send_response(client_socket, {'success': True, 'path': current_dir})
                        else:
                            self.send_response(client_socket, {'success': False, 'error': '目录不存在'})
                    
                    elif cmd_type == 'download':
                        # 下载文件
                        file_path = command.get('path', '')
                        full_path = os.path.join(self.root_dir, file_path.lstrip('/'))
                        
                        if os.path.isfile(full_path):
                            # 发送文件信息
                            file_size = os.path.getsize(full_path)
                            self.send_response(client_socket, {
                                'success': True,
                                'size': file_size
                            })
                            
                            # 等待客户端确认
                            client_socket.recv(1024)  # 简单的确认
                            
                            # 发送文件内容
                            with open(full_path, 'rb') as f:
                                while True:
                                    chunk = f.read(4096)
                                    if not chunk:
                                        break
                                    client_socket.sendall(chunk)
                            
                            log_message = f"文件下载: {file_path} 给 {client_addr[0]}"
                            self.log_signal.emit(log_message)
                            logger.info(log_message)
                        else:
                            self.send_response(client_socket, {'success': False, 'error': '文件不存在'})
                    
                    elif cmd_type == 'upload':
                        # 上传文件
                        file_path = command.get('path', '')
                        file_size = command.get('size', 0)
                        
                        full_path = os.path.join(self.root_dir, file_path.lstrip('/'))
                        # 确保目录存在
                        os.makedirs(os.path.dirname(full_path), exist_ok=True)
                        
                        # 发送确认
                        self.send_response(client_socket, {'success': True})
                        
                        # 接收文件内容
                        received_size = 0
                        with open(full_path, 'wb') as f:
                            while received_size < file_size:
                                chunk = client_socket.recv(min(4096, file_size - received_size))
                                if not chunk:
                                    break
                                f.write(chunk)
                                received_size += len(chunk)
                        
                        if received_size == file_size:
                            log_message = f"文件上传: {file_path} 来自 {client_addr[0]}"
                            self.log_signal.emit(log_message)
                            logger.info(log_message)
                        else:
                            log_message = f"文件上传失败: {file_path} 来自 {client_addr[0]}"
                            self.log_signal.emit(log_message)
                            logger.warning(log_message)
                            if os.path.exists(full_path):
                                os.remove(full_path)
                    
                    else:
                        self.send_response(client_socket, {'success': False, 'error': '未知命令'})
                
                except json.JSONDecodeError:
                    self.send_response(client_socket, {'success': False, 'error': '无效的命令格式'})
                except Exception as e:
                    self.send_response(client_socket, {'success': False, 'error': str(e)})
        
        except Exception as e:
            log_message = f"客户端处理错误 {client_addr[0]}: {str(e)}"
            self.log_signal.emit(log_message)
            logger.error(log_message)
        finally:
            # 关闭客户端连接
            try:
                client_socket.close()
            except:
                pass
            
            # 从客户端列表中移除
            self.clients = [(sock, thread) for sock, thread in self.clients if sock != client_socket]
            log_message = f"客户端断开: {client_addr[0]}:{client_addr[1]}"
            self.log_signal.emit(log_message)
            logger.info(log_message)
    
    def list_directory(self, path):
        full_path = os.path.join(self.root_dir, path.lstrip('/'))
        if not os.path.isdir(full_path):
            return []
        
        items = []
        try:
            for item in os.listdir(full_path):
                item_path = os.path.join(full_path, item)
                if os.path.isdir(item_path):
                    items.append({
                        'name': item,
                        'type': 'dir'
                    })
                else:
                    items.append({
                        'name': item,
                        'type': 'file',
                        'size': os.path.getsize(item_path),
                        'mtime': os.path.getmtime(item_path)
                    })
        except Exception as e:
            log_message = f"列出目录错误 {path}: {str(e)}"
            self.log_signal.emit(log_message)
            logger.error(log_message)
        
        return items
    
    def _normalize_path(self, current_dir, target_path):
        # 规范化路径
        if target_path.startswith('/'):
            # 绝对路径
            path_parts = target_path.split('/')
        else:
            # 相对路径
            path_parts = current_dir.split('/') + target_path.split('/')
        
        # 处理路径
        normalized_parts = []
        for part in path_parts:
            if part == '.' or part == '':
                continue
            elif part == '..':
                if normalized_parts:
                    normalized_parts.pop()
            else:
                normalized_parts.append(part)
        
        return '/' + '/'.join(normalized_parts)
    
    def send_response(self, socket, response):
        # 发送JSON响应
        try:
            data = json.dumps(response).encode('utf-8')
            socket.sendall(data)
        except Exception as e:
            log_message = f"发送响应错误: {str(e)}"
            self.log_signal.emit(log_message)
            logger.error(log_message)