"""Uma pasta de diagnóstico por execução, usada pela API e pelos testes."""

import asyncio
import json
import logging
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


@contextmanager
def record_run(name: str, logger: logging.Logger, **details) -> Generator[Path, None, None]:
    started = datetime.now(timezone.utc)
    # Hora local legível; usa hífen porque o Windows não permite ':' em pastas.
    # O sufixo distingue execuções iniciadas no mesmo segundo.
    run_dir = Path(__file__).resolve().parents[1] / "tests" / "artifacts" / (
        f"{started.astimezone():%d_%m_%Y_%H-%M-%S}_{name}_{uuid4().hex[:8]}"
    )
    run_dir.mkdir(parents=True, exist_ok=False)
    debug_dir = run_dir / "debug"
    debug_dir.mkdir()
    metadata = {"test": name, "started_at": started.isoformat(), "status": "running", **details}

    def save_metadata():
        (debug_dir / "run.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    save_metadata()
    handler = logging.FileHandler(debug_dir / f"{name}.log", mode="a", encoding="utf-8")
    previous_level, previous_propagate = logger.level, logger.propagate
    try:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.setLevel(logging.INFO)
        logger.propagate = False
        logger.addHandler(handler)
        logger.info("========== INÍCIO | %s ==========", name)
        logger.info("Detalhes: %s", details)
        yield run_dir
        metadata["status"] = "success"
        logger.info("========== FIM | SUCESSO ==========")
    except asyncio.CancelledError:
        metadata["status"] = "cancelled"
        logger.info("========== FIM | CANCELADO ==========")
        raise
    except BaseException as error:
        # Inclui interrupções: o diretório continua disponível para diagnóstico.
        metadata["status"] = "interrupted" if isinstance(error, KeyboardInterrupt) else "error"
        metadata["error_type"] = type(error).__name__
        cause = error
        while isinstance(cause, BaseExceptionGroup) and len(cause.exceptions) == 1:
            cause = cause.exceptions[0]
        metadata["error_summary"] = str(cause)
        logger.exception("========== FIM | ERRO OU INTERRUPÇÃO ==========")
        raise
    finally:
        metadata["finished_at"] = datetime.now(timezone.utc).isoformat()
        try:
            save_metadata()
            # O relato principal termina com o estado real, sem incluir tracebacks ou snapshots.
            report = run_dir / "agent.md"
            if report.exists():
                status = {"success": "Concluído", "error": "Falhou", "interrupted": "Interrompido",
                          "cancelled": "Cancelado"}
                with report.open("a", encoding="utf-8") as stream:
                    stream.write(f"## Estado final: {status[metadata['status']]}\n\n")
                    if metadata.get("error_type"):
                        stream.write(f"**Erro:** {metadata['error_summary']}\n\n")
                    elapsed = (datetime.now(timezone.utc) - started).total_seconds()
                    stream.write(f"**Duração total:** {elapsed:.2f} s\n\n")
                    stream.write(f"[Debug completo](debug/{name}.log)\n")
        finally:
            logger.removeHandler(handler)
            handler.close()
            logger.setLevel(previous_level)
            logger.propagate = previous_propagate
