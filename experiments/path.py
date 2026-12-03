import pathlib as path


def check_size(PATH, size_type="B"):
    p = path.Path(PATH)
    actual_size = p.stat().st_size

    if size_type == "B":
        return actual_size
    elif size_type == "KB":
        return actual_size / 1024
    elif size_type == "MB":
        return actual_size / 1024 ** 2
    elif size_type == "GB":
        return actual_size / 1024 ** 3
    else:
        raise ValueError("Invalid size type")

def format_size(size):
    if size < 1024:
        return f"{size:.2f} B"
    elif size < 1024 ** 2:
        return f"{size / 1024:.2f} KB"
    elif size < 1024 ** 3:
        return f"{size / 1024 ** 2:.2f} MB"
    elif size < 1024 ** 4:
        return f"{size / 1024 ** 3:.2f} GB"
    else:
        return f"{size / 1024 ** 4:.2f} TB"

def check_dir(PATH):
    p = path.Path(PATH).is_dir()
    return p

def check_large(PATH):
    L_FileName = []
    L_Size = []
    dir_path = path.Path(PATH)
    for file in dir_path.iterdir():
        if file.is_file():
            f_size = check_size(file,"B")
            L_FileName.append(file)
            L_Size.append(f_size)
    Final_L_Size = max(L_Size)
    Final_L_FileName = L_FileName[L_Size.index(Final_L_Size)]
    return Final_L_FileName, format_size(Final_L_Size)


def check_exist(PATH, indent=0, depth=0):
    p = path.Path(PATH)
    if p.exists():
        if depth == 0:
            print(f"\n\nPath exists: Yes")
            P_type = check_dir(PATH)
            P_size = p.stat().st_size
            if P_type:
                print(f"Type: Directory")
                print(f"Name: {path.PureWindowsPath(PATH).name}")
                print(f"Parent: {path.PureWindowsPath(PATH).parent}")
                print(f"Absolute Path: {path.Path(PATH).resolve()}")
            else:
                print(f"Type: File")
                print(f"Name: {path.PureWindowsPath(PATH).name}")
                print(f"Parent: {path.PureWindowsPath(PATH).parent}")
                print(f"Absolute Path: {path.Path(PATH).resolve()}")
                print(f"Extention: {path.PureWindowsPath(PATH).suffix}")
                if P_size < 1024:
                    print(f"Size: {check_size(PATH, 'B'):.2f} B")
                elif (1024 < P_size < 1048576):
                    print(f"Size: {check_size(PATH, 'KB'):.2f} KB")
                elif (1048576 < P_size < 1073741824):
                    print(f"Size: {check_size(PATH, 'MB'):.2f} MB")
                else:
                    print(f"Size: {check_size(PATH, 'GB'):.2f} GB")
            return P_type
        else:
            P_type = check_dir(PATH)
            return P_type
    else:
        print(f"{indent}Path doesn't exists: No")


if __name__ == '__main__':
    PATH = input("Enter the path: ")
    check_exist(PATH)