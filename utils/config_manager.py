import os

def update_env_variable(key, value, file_path="config/envs/services.env"):
    """Updates or adds an environment variable in the specified file and current session."""
    # Ensure directory exists
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    if not os.path.exists(file_path):
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(f"{key}={value}\n")
        os.environ[key] = value
        return

    with open(file_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    updated = False
    new_lines = []
    for line in lines:
        if line.strip().startswith(f"{key}="):
            new_lines.append(f"{key}={value}\n")
            updated = True
        else:
            new_lines.append(line)

    if not updated:
        # Add newline if the last line doesn't have one
        if new_lines and not new_lines[-1].endswith("\n"):
            new_lines[-1] += "\n"
        new_lines.append(f"{key}={value}\n")

    with open(file_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)

    os.environ[key] = value
