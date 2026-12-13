"""HTTP layer (the "waiter"): receives requests, calls service.py, sends responses.

Start the server from the project folder with:   uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs in a browser.
"""
from typing import List, Literal, Optional
from fastapi import Depends, FastAPI, Header, Request, Response
from pydantic import BaseModel
from fastapi.responses import JSONResponse

from app import service
from app.db import connect

app = FastAPI(title="Approval Desk")


def get_conn():
    """Give each request its own database connection, and always close it afterwards."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


@app.exception_handler(service.ServiceError)
def handle_service_error(request: Request, exc: service.ServiceError):
    """Turn a kitchen error (NotFound, Forbidden, ...) into the matching HTTP response."""
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})



# ---------- Request bodies ----------
# Pydantic checks the shape of each request (types, required fields)
# before our code runs. A malformed body gets 422 automatically.

class DraftIn(BaseModel):
    content: str  



class DecisionIn(BaseModel):
    stage: int
    decision: Literal["approve", "return"]
    reason: Optional[str] = None  



class StageIn(BaseModel):
    name: str
    approver_id: int
    allows_early_return: bool = False


class PathIn(BaseModel):
    stages: List[StageIn]    


@app.get("/reports/{report_id}")
def read_report(report_id: int, conn=Depends(get_conn)):
    """Current status and full history of one report."""
    return service.get_report(conn, report_id)




@app.post("/reports/{report_id}/versions", status_code=201)
def create_draft(report_id: int, body: DraftIn,
                 user_id: int = Header(..., alias="X-User-Id"), conn=Depends(get_conn)):
    """Create a new draft version of a report."""
    return service.create_draft(conn, user_id, report_id, body.content)


@app.patch("/versions/{version_id}")
def edit_draft(version_id: int, body: DraftIn,
               user_id: int = Header(..., alias="X-User-Id"), conn=Depends(get_conn)):
    """Change the text of a draft."""
    return service.edit_draft(conn, user_id, version_id, body.content)



@app.post("/versions/{version_id}/submit")
def submit_version(version_id: int,
                   user_id: int = Header(..., alias="X-User-Id"), conn=Depends(get_conn)):
    """Send a draft into approval at stage 1."""
    return service.submit_version(conn, user_id, version_id)



@app.post("/versions/{version_id}/decisions", status_code=201)
def record_decision(version_id: int, body: DecisionIn, response: Response,
                    user_id: int = Header(..., alias="X-User-Id"), conn=Depends(get_conn)):
    """Approve or return one stage. A repeat of the same decision returns 200 and saves nothing."""
    result, is_repeat = service.record_decision(
        conn, user_id, version_id, body.stage, body.decision, body.reason
    )
    if is_repeat:
        response.status_code = 200
    return result




@app.get("/clients/{client_id}/approval-path")
def read_path(client_id: int, conn=Depends(get_conn)):
    """A client's current approval path."""
    return service.get_path(conn, client_id)


@app.put("/clients/{client_id}/approval-path")
def change_path(client_id: int, body: PathIn,
                user_id: int = Header(..., alias="X-User-Id"), conn=Depends(get_conn)):
    """Replace a client's approval path (admin only). Submitted versions are unaffected."""
    stages = [s.model_dump() for s in body.stages]
    return service.change_path(conn, user_id, client_id, stages)    