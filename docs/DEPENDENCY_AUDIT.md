# Dependency audit (full checkout)

Method: AST scan of every Python file in the repo (163 top-level
import roots), mapped distribution → import module, plus string/dynamic
reference checks for anything without a direct import.

## Result
Every core dependency in `requirements/base.txt` is used directly, except
four with no direct import — all four are still required:

| Package | Why it stays |
|---|---|
| `python-multipart` | FastAPI `UploadFile`/`Form` routes need it at runtime |
| `langchain-community` | LangChain integration surface; removing risks breaking provider/tool loading |
| `langchain-ollama` | Ollama provider path (local, keyless option) |
| `tqdm` | Progress bars in model/embedding downloads; also a transitive dep of the ML stack |

Conclusion: **no dependency was removed** — there is no
strongly-evidenced unused package, and removing any of the four above
would break uploads, a provider path, or download UX. Locks unchanged.

Re-run this audit when adding/removing features; remove a package only
with zero imports, zero string references, and a passing full test +
smoke run.
