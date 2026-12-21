import os
import shutil
import importlib.util
import sys
import subprocess

def check_vmrun():
    paths = [
        os.environ.get('VMRUN'),
        r'C:\Program Files (x86)\VMware\VMware Workstation\vmrun.exe',
        r'C:\Program Files\VMware\VMware Workstation\vmrun.exe'
    ]
    for path in paths:
        if path and os.path.isfile(path):
            return path
    return None

def check_packages():
    packages = ['paramiko', 'fabric', 'yaml']
    missing = []
    for package in packages:
        if not importlib.util.find_spec(package):
            missing.append(package)
    return missing

def check_ollama():
    return os.path.isfile(r'D:\vm\ollama.exe')

def check_disk_space():
    total, used, free = shutil.disk_usage('D:')
    return free > 10 * 1024 * 1024 * 1024  # 10GB

def check_vm_folders():
    folders = ['iso', 'vms', 'evidence', 'secrets', 'manuals']
    for folder in folders:
        if not os.path.isdir(os.path.join(r'D:\vm', folder)):
            return False
    return True

def install_packages(missing):
    for package in missing:
        subprocess.run([sys.executable, '-m', 'pip', 'install', package])

def main():
    vmrun_path = check_vmrun()
    missing_packages = check_packages()
    ollama_exists = check_ollama()
    disk_space = check_disk_space()
    vm_folders = check_vm_folders()

    if not vmrun_path:
        print("vmrun.exe not found")
    if missing_packages:
        print(f"Missing packages: {', '.join(missing_packages)}")
    if not ollama_exists:
        print("ollama.exe not found")
    if not disk_space:
        print("Less than 10GB free space on D:")
    if not vm_folders:
        print("Missing VM folders")

    if vmrun_path and not missing_packages and ollama_exists and disk_space and vm_folders:
        return 0
    else:
        return 1

if __name__ == "__main__":
    if '--install' in sys.argv:
        missing_packages = check_packages()
        if missing_packages:
            install_packages(missing_packages)
    sys.exit(main())
