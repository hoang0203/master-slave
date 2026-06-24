import os


from dotenv import load_dotenv

load_dotenv(override=True)
DATA_BASE_PATH = os.getenv("DATA_BASE_PATH")

def get_all_file_path(folder_path: str):
    files = []
    for file in os.listdir(folder_path):
        path = os.path.join(folder_path,file)
        if os.path.isfile(path):
            files.append(path)
        else:
            result = get_all_file_path(path)
            files += result
    return files
    

if __name__ == "__main__":
    files = get_all_file_path(DATA_BASE_PATH)

    for path in files:
        os.remove(path)
    