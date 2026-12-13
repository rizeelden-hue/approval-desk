"""HTTP layer (the "waiter"): receives requests, calls service.py, sends responses.

Start the server from the project folder with:   uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs in a browser.
"""
from fastapi import Depends, FastAPI, Request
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


@app.get("/reports/{report_id}")
def read_report(report_id: int, conn=Depends(get_conn)):
    """Current status and full history of one report."""
    return service.get_report(conn, report_id)