import socket
import json
import os
import time
from src.logger import logger

class FtpClient:
    def __init__(self, host='127.0.0.1', port=2121):
        self.host = host
        self.port = port
        self.socket = None
        self.connected = False
        self.current_dir = "/"
    
    def connect(self, timeout=30):
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(timeout)  # 设置连接超时
            self.socket.connect((self.host, self.port))
            self.connected = True
            self.current_dir = "/"
            logger.info(f"客户端连接到 {self.host}:{self.port} 成功")
            return True
        except Exception as e:
            self.connected = False
            if self.socket:
                self.socket.close()
                self.socket = None
            logger.error(f"客户端连接到 {self.host}:{self.port} 失败: {str(e)}")
            raise e
    
    def disconnect(self):
        if self.socket:
            try:
                self.socket.close()
                logger.info(f"客户端从 {self.host}:{self.port} 断开连接")
            except Exception as e:
                logger.warning(f"客户端断开连接时出错: {str(e)}")
            finally:
                self.socket = None
                self.connected = False
                self.current_dir = "/"
    
    def send_command(self, command, timeout=30):
        if not self.connected or not self.socket:
            logger.error("尝试发送命令时未连接到服务器")
            raise Exception("未连接到服务器")
        
        original_timeout = None
        try:
            # 临时设置接收超时
            original_timeout = self.socket.gettimeout()
            self.socket.settimeout(timeout)
            
            # 发送命令
            self.socket.sendall(json.dumps(command).encode('utf-8'))
            logger.debug(f"发送命令: {command}")
            
            # 接收完整响应，添加超时保护
            response_data = b''
            start_time = time.time()
            
            while time.time() - start_time < timeout:
                try:
                    chunk = self.socket.recv(4096)  # 增加缓冲区大小
                    if not chunk:
                        break
                    response_data += chunk
                    
                    # 尝试解析JSON，如果成功则退出循环
                    try:
                        response_str = response_data.decode('utf-8')
                        response = json.loads(response_str)
                        logger.debug(f"接收响应: {response}")
                        return response
                    except ValueError:  # 使用更通用的ValueError代替json.JSONDecodeError
                        # 如果不是完整的JSON，继续接收
                        continue
                except socket.timeout:
                    logger.warning("接收数据超时，继续等待...")
                    # 继续循环，直到总超时时间到达
                    continue
            
            # 如果超时或接收完成但仍无法解析JSON，抛出错误
            if time.time() - start_time >= timeout:
                raise Exception(f"接收服务器响应超时（{timeout}秒）")
            else:
                raise Exception("无法接收完整的响应数据或响应格式错误")
        except ValueError as je:  # 使用ValueError捕获JSON解析错误
            logger.error(f"JSON解析错误: {str(je)}")
            raise Exception(f"加载远程文件失败: {str(je)}")
        except Exception as e:
            logger.error(f"发送命令时出错: {str(e)}")
            self.disconnect()
            raise e
        finally:
            # 恢复原始超时设置
            if original_timeout is not None and hasattr(self, 'socket') and self.socket:
                self.socket.settimeout(original_timeout)
    
    def list_files(self):
        logger.info(f"列出当前目录 {self.current_dir} 的文件")
        command = {'type': 'list'}
        response = self.send_command(command)
        
        if response.get('success'):
            files = response.get('data', [])
            logger.debug(f"列出文件成功，共 {len(files)} 个项目")
            return files
        else:
            error_msg = response.get('error', '列出文件失败')
            logger.error(f"列出文件失败: {error_msg}")
            raise Exception(error_msg)
    
    def change_directory(self, path):
        logger.info(f"切换目录到: {path}")
        command = {'type': 'cd', 'path': path}
        response = self.send_command(command)
        
        if response.get('success'):
            self.current_dir = response.get('path', self.current_dir)
            logger.info(f"目录切换成功，当前目录: {self.current_dir}")
            return True
        else:
            error_msg = response.get('error', '切换目录失败')
            logger.error(f"切换目录失败: {error_msg}")
            raise Exception(error_msg)
    
    def download_file(self, remote_path, local_path, timeout=120):
        logger.info(f"开始下载文件: 远程路径={remote_path}, 本地路径={local_path}")
        # 确保远程路径是绝对路径
        if not remote_path.startswith('/'):
            remote_path = os.path.normpath(os.path.join(self.current_dir, remote_path)).replace('\\', '/')
            if not remote_path.startswith('/'):
                remote_path = '/' + remote_path
        
        # 发送下载请求
        command = {'type': 'download', 'path': remote_path}
        response = self.send_command(command, timeout=30)
        
        if not response.get('success'):
            error_msg = response.get('error', '下载失败')
            logger.error(f"下载文件失败: {error_msg}")
            raise Exception(error_msg)
        
        file_size = response.get('size', 0)
        logger.debug(f"文件大小: {file_size} 字节")
        
        # 临时设置文件传输超时
        original_timeout = self.socket.gettimeout()
        self.socket.settimeout(timeout)
        
        try:
            # 发送确认接收
            self.socket.sendall(b'ok')
            
            # 确保本地目录存在
            local_dir = os.path.dirname(local_path)
            if local_dir and not os.path.exists(local_dir):
                os.makedirs(local_dir)
                logger.debug(f"创建本地目录: {local_dir}")
            
            # 接收文件内容
            received_size = 0
            start_time = time.time()
            
            with open(local_path, 'wb') as f:
                while received_size < file_size and time.time() - start_time < timeout:
                    try:
                        chunk_size = min(4096, file_size - received_size)
                        chunk = self.socket.recv(chunk_size)
                        if not chunk:
                            logger.error("连接中断，下载失败")
                            raise Exception("连接中断，下载失败")
                        f.write(chunk)
                        received_size += len(chunk)
                    except socket.timeout:
                        elapsed = time.time() - start_time
                        if elapsed >= timeout:
                            raise Exception(f"文件下载超时（{timeout}秒）")
                        logger.warning(f"下载数据块超时，已用时{elapsed:.1f}秒，继续等待...")
                        continue
            
            # 检查是否超时
            if time.time() - start_time >= timeout:
                if os.path.exists(local_path):
                    os.remove(local_path)
                logger.error(f"文件下载超时（{timeout}秒）。已接收: {received_size}/{file_size} 字节")
                raise Exception(f"文件下载超时（{timeout}秒）")
            
            if received_size != file_size:
                if os.path.exists(local_path):
                    os.remove(local_path)
                logger.error(f"文件大小不匹配，下载失败。期望: {file_size} 字节，实际接收: {received_size} 字节")
                raise Exception("文件大小不匹配，下载失败")
            
            logger.info(f"文件下载成功: {local_path}")
            return True
        except Exception as e:
            logger.error(f"下载文件时出错: {str(e)}")
            if os.path.exists(local_path):
                os.remove(local_path)
            raise e
        finally:
            # 恢复原始超时设置
            if hasattr(self, 'socket') and self.socket:
                self.socket.settimeout(original_timeout)
    
    def upload_file(self, local_path, remote_path, timeout=120):
        logger.info(f"开始上传文件: 本地路径={local_path}, 远程路径={remote_path}")
        # 检查本地文件是否存在
        if not os.path.isfile(local_path):
            logger.error(f"本地文件不存在: {local_path}")
            raise Exception("本地文件不存在")
        
        # 确保远程路径是绝对路径
        if not remote_path.startswith('/'):
            remote_path = os.path.normpath(os.path.join(self.current_dir, remote_path)).replace('\\', '/')
            if not remote_path.startswith('/'):
                remote_path = '/' + remote_path
        
        file_size = os.path.getsize(local_path)
        logger.debug(f"文件大小: {file_size} 字节")
        
        # 发送上传请求
        command = {
            'type': 'upload',
            'path': remote_path,
            'size': file_size
        }
        
        response = self.send_command(command, timeout=30)
        
        if not response.get('success'):
            error_msg = response.get('error', '上传失败')
            logger.error(f"上传请求失败: {error_msg}")
            raise Exception(error_msg)
        
        # 临时设置文件传输超时
        original_timeout = self.socket.gettimeout()
        self.socket.settimeout(timeout)
        
        # 发送文件内容
        sent_size = 0
        try:
            start_time = time.time()
            
            with open(local_path, 'rb') as f:
                while sent_size < file_size and time.time() - start_time < timeout:
                    try:
                        chunk = f.read(4096)
                        if not chunk:
                            break
                        # 分块发送，确保每个块都发送成功
                        sent = 0
                        while sent < len(chunk):
                            sent += self.socket.send(chunk[sent:])
                        sent_size += len(chunk)
                    except socket.timeout:
                        elapsed = time.time() - start_time
                        if elapsed >= timeout:
                            raise Exception(f"文件上传超时（{timeout}秒）")
                        logger.warning(f"上传数据块超时，已用时{elapsed:.1f}秒，继续等待...")
                        continue
            
            # 检查是否超时
            if time.time() - start_time >= timeout:
                logger.error(f"文件上传超时（{timeout}秒）。已发送: {sent_size}/{file_size} 字节")
                raise Exception(f"文件上传超时（{timeout}秒）")
            
            if sent_size != file_size:
                logger.error(f"文件发送不完整，上传失败。期望: {file_size} 字节，实际发送: {sent_size} 字节")
                raise Exception("文件发送不完整，上传失败")
            
            logger.info(f"文件上传成功: {remote_path}")
            return True
        except Exception as e:
            logger.error(f"上传文件时出错: {str(e)}")
            raise e
        finally:
            # 恢复原始超时设置
            if hasattr(self, 'socket') and self.socket:
                self.socket.settimeout(original_timeout)
    
    def get_current_directory(self):
        return self.current_dir
    
    def __del__(self):
        self.disconnect()