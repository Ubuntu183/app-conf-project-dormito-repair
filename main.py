from fastapi import FastAPI

app = FastAPI(
    title="Project Name",
    description="Project description",
    version="0.2.0"
)

TEAM_NAME = "dormito-repair"


@app.get("/")
async def root():
    """Root endpoint."""
    return {"message": "Hello World"}


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.get("/version")
async def version():
    """Версия приложения и имя команды."""
    return {"version": app.version, "team": TEAM_NAME}
