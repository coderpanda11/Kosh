import pathlib as path
import sys
from pathlib import Path as _Path

sys.path.insert(0, str(_Path(__file__).resolve().parent))
import path as pt


def file_recursive(PATH, depth=0):
    dir_path = path.Path(PATH)
    indent = "    " * depth
    if pt.check_exist(PATH, indent, depth):
        if pt.check_dir(PATH):
            print(f"{indent}Contents of the folder {path.PureWindowsPath(PATH).name}:")
            for file in dir_path.iterdir():
                if not file.is_file():
                    print(f"{indent}[FOLDER] {file.name}")
                    sub_dir = dir_path  / file.name
                    file_recursive(sub_dir, depth+1)
                else:
                    print(f"{indent}[FILE] {file.name}")
                    
        else:
            print(f"{indent}[File] {path.PureWindowsPath(PATH).name}")
    else:
        print(f"\n\n{indent}Path doesn't exists: No")


def folder_file_count(PATH):
    Total_Folders = 0
    Total_Files = 0
    Total_Folder_size = 0
    dir_path = path.Path(PATH)
    for file in dir_path.iterdir():
        if file.is_file():
            Total_Files += 1
            Total_Folder_size += pt.check_size(file, "B")
        elif file.is_dir():
            Total_Folders   += 1
            child_folders, child_files, child_size = folder_file_count(file)
            Total_Folders += child_folders
            Total_Files += child_files
            Total_Folder_size += child_size
    return Total_Folders, Total_Files, Total_Folder_size

def file_type_count(PATH):
    file_types = {}
    dir_path = path.Path(PATH)
    for file in dir_path.iterdir():
        if file.is_file():
            f_extentions = file.suffix
            file_types[f_extentions] = file_types.get(f_extentions,0)+1
    return file_types


def folder_scanner(PATH):
    dir_path = path.Path(PATH)
    if pt.check_dir(PATH):
        print(f"===================================================")
        print(f"\nDirectory: {dir_path.name}\n")
        Total_folders, Total_files, Total_size = folder_file_count(PATH)
        L_FileName, L_Size = pt.check_large(PATH)
        File_Types = file_type_count(PATH)
        print(f"Total Folders: {Total_folders}")
        print(f"Total Files: {Total_files}")
        print(f"Total Folder Size: {pt.format_size(Total_size)}")
        print(f"\nFile Type Summary:")
        print(f"---------------------------------------------------")
        for extention, count in File_Types.items():
            print(f"{extention}\t: {count} files")

        print(f"\nLargest File:")
        print(f"---------------------------------------------------")
        print(f"Name: {L_FileName}")
        print(f"Size: {L_Size}")
    else:
        print(f"Path {PATH} is not a directory")



if __name__ == '__main__':
    PATH = input("Enter the path: ")
    choice=int(input("Choose what to display:"))
    if choice == 1:
        file_recursive(PATH)
    else:
        folder_scanner(PATH)