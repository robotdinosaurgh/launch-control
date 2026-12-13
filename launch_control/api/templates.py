"""Routes for templates (LC-19a): the generic projects a new one can start from."""

from fastapi import APIRouter

from launch_control.responses import CreatedOut, Page, TemplateOut
from launch_control.schemas import ProjectIn
from launch_control.services import templates


router = APIRouter()


@router.get("/api/v1/templates", response_model=Page[TemplateOut])
def list_templates():
    """Every template of this version, in a fixed order. There are few, so this is always one page."""
    found = [templates.summary(name, t) for name, t in templates.available().items()]
    return {"items": found, "next_cursor": None, "total": len(found)}


@router.post("/api/v1/templates/{t}/projects", status_code=201, response_model=CreatedOut)
def create_from_template(t: str, body: ProjectIn):
    """A new project with the records of the template, and the details given here, as for POST /projects. Each use
    makes a separate project with new IDs. Nothing in it has a day until the release is planned."""
    return {"id": templates.create(t, body.model_dump(exclude={"revision"}))}
