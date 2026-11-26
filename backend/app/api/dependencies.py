from typing import Annotated

from fastapi import BackgroundTasks, Depends, Query
from sqlalchemy.orm import Session

from app.core.auth import AdminUser, AnyUser, CurrentUser, Writer  # noqa: F401  (re-exported for routes)
from app.database.session import get_db
from app.services.firebase import DocumentStore, get_document_store
from app.services.mirror import Mirror

DB = Annotated[Session, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


def get_mirror(background: BackgroundTasks, store: DocumentStore = Depends(get_document_store)) -> Mirror:
    return Mirror(store, background)


MirrorDep = Annotated[Mirror, Depends(get_mirror)]
