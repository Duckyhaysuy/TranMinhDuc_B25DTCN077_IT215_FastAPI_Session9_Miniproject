from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, timezone
import re

app = FastAPI()

tasks_db = [
    {"id": 1, "title": "Thiết kế cơ sở dữ liệu Shop AI", "description": "Xây dựng các bảng và stored procedure", "assignee": "QuyDev", "priority": 1, "status": "todo", "created_at": "2026-07-01T09:50:00Z", "internal_notes": "Ưu tiên xong trước sprint 1"},
    {"id": 2, "title": "Thiết kế giao diện Dashboard", "description": "Vẽ wireframe cho trang quản trị", "assignee": "MinhUI", "priority": 2, "status": "in_progress", "created_at": "2026-07-01T10:00:00Z", "internal_notes": "Chờ feedback khách hàng"}
]

next_id = 3
ALLOWED_STATUS = ["todo", "in_progress", "done"]


class TaskCreateSchema(BaseModel):
    title: str = Field(..., min_length=3, max_length=150)
    description: str = Field(..., min_length=1)
    assignee: str = Field(..., min_length=2)
    priority: int = Field(..., ge=1, le=5)


class TaskUpdateSchema(BaseModel):
    title: str = Field(..., min_length=3, max_length=150)
    description: str = Field(..., min_length=1)
    assignee: str = Field(..., min_length=2)
    priority: int = Field(..., ge=1, le=5)
    status: str = Field(...)


class TaskPublicResponse(BaseModel):
    id: int
    title: str
    description: str
    assignee: str
    priority: int
    status: str
    created_at: str


def to_public(task: dict) -> dict:
    return TaskPublicResponse(**task).model_dump()


def build_envelope(status_code: int, message: str, data, error, path: str):
    return {
        "statusCode": status_code,
        "message": message,
        "data": data,
        "error": error,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "path": path
    }


@app.exception_handler(HTTPException)
def http_exception_handler(request: Request, exc: HTTPException):
    detail = exc.detail
    if isinstance(detail, dict):
        message = detail.get("message", "Đã có lỗi xảy ra")
        error = detail.get("error", "")
    else:
        message = str(detail)
        error = str(detail)
    envelope = build_envelope(exc.status_code, message, None, error, str(request.url.path))
    return JSONResponse(status_code=exc.status_code, content=envelope)


@app.exception_handler(RequestValidationError)
def validation_exception_handler(request: Request, exc: RequestValidationError):
    envelope = build_envelope(422, "Lỗi: Dữ liệu đầu vào sai định dạng hoặc thiếu trường bắt buộc!", None, "ERR-VAL-422: Gateway validation error: Input json parameters datatype hints mismatch or core required fields missing.", str(request.url.path))
    return JSONResponse(status_code=422, content=envelope)


@app.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_task(task: TaskCreateSchema, request: Request):
    global next_id
    for t in tasks_db:
        if t["title"] == task.title:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"message": "Lỗi: Tiêu đề công việc này đã tồn tại trong nhóm!", "error": "ERR-TASK-01: Task conflict: Title field values duplicates an existing record in the temporary database storage."})

    new_task = {
        "id": next_id,
        "title": task.title,
        "description": task.description,
        "assignee": task.assignee,
        "priority": task.priority,
        "status": "todo",
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "internal_notes": ""
    }
    tasks_db.append(new_task)
    next_id += 1

    return build_envelope(201, "Tạo mới công việc nhóm thành công!", to_public(new_task), None, str(request.url.path))


@app.get("/tasks/search")
def search_tasks(request: Request, keyword: Optional[str] = None, status_filter: Optional[str] = None):
    result = tasks_db

    if keyword:
        pattern = re.compile(keyword, re.IGNORECASE)
        result = [t for t in result if pattern.search(t["title"]) or pattern.search(t["assignee"])]

    if status_filter:
        result = [t for t in result if t["status"] == status_filter]

    public_result = [to_public(t) for t in result]

    return build_envelope(200, "Tìm kiếm công việc thành công!", {"total": len(public_result), "tasks": public_result}, None, str(request.url.path))


@app.get("/tasks/{task_id}")
def get_task(task_id: int, request: Request):
    task = next((t for t in tasks_db if t["id"] == task_id), None)

    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"message": "Lỗi: Không tìm thấy ID công việc yêu cầu trong hệ thống!", "error": "ERR-TASK-04: Resource missing error: Target task entity parameter [task_id] can not be located within current active database scope."})

    return build_envelope(200, "Lấy chi tiết công việc thành công!", to_public(task), None, str(request.url.path))


@app.put("/tasks/{task_id}")
def update_task(task_id: int, task_update: TaskUpdateSchema, request: Request):
    task = next((t for t in tasks_db if t["id"] == task_id), None)

    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"message": "Lỗi: Không tìm thấy ID công việc yêu cầu trong hệ thống!", "error": "ERR-TASK-04: Resource missing error: Target task entity parameter [task_id] can not be located within current active database scope."})

    if task_update.status not in ALLOWED_STATUS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"message": "Lỗi: Trạng thái công việc cập nhật không đúng quy định!", "error": "ERR-TASK-03: Business logic error: Invalid task status value. Allowed enumerated selection list: ['todo', 'in_progress', 'done']."})

    task["title"] = task_update.title
    task["description"] = task_update.description
    task["assignee"] = task_update.assignee
    task["priority"] = task_update.priority
    task["status"] = task_update.status

    return build_envelope(200, "Cập nhật công việc thành công!", to_public(task), None, str(request.url.path))


@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, request: Request):
    for index, t in enumerate(tasks_db):
        if t["id"] == task_id:
            tasks_db.pop(index)
            return

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"message": "Lỗi: Không tìm thấy ID công việc yêu cầu trong hệ thống!", "error": "ERR-TASK-04: Resource missing error: Target task entity parameter [task_id] can not be located within current active database scope."})


