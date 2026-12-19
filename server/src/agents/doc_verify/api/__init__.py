"""FastAPI router export for `doc_verify`."""


def get_router():
    from agents.doc_verify.api.routes import router

    return router


__all__ = ["get_router"]
