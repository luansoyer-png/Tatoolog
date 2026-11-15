import os
import shutil
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Tuple, List
from src.config import DB_PATH, ATTACHMENTS_DIR, BACKUPS_DIR, STORAGE_DIR
from src.auth.security import log_audit
from src.auth.session import current_session


class BackupManager:
    @staticmethod
    def create_backup(destination_folder: Path = None) -> Tuple[bool, str]:
        """
        Create a timestamped .zip backup containing the SQLite database
        and attachments folder.
        """
        try:
            if destination_folder is None:
                destination_folder = BACKUPS_DIR
            destination_folder = Path(destination_folder)
            destination_folder.mkdir(parents=True, exist_ok=True)

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_filename = f"tatoolog_backup_{timestamp}.zip"
            backup_filepath = destination_folder / backup_filename

            with zipfile.ZipFile(backup_filepath, "w", zipfile.ZIP_DEFLATED) as zipf:
                # 1. Add SQLite Database
                if DB_PATH.exists():
                    zipf.write(DB_PATH, arcname="tatoolog.db")

                # 2. Add Attachments
                if ATTACHMENTS_DIR.exists():
                    for root, _, files in os.walk(ATTACHMENTS_DIR):
                        for file in files:
                            full_p = Path(root) / file
                            rel_p = full_p.relative_to(ATTACHMENTS_DIR.parent)
                            zipf.write(full_p, arcname=str(rel_p))

                # 3. Add Photos Storage (Section 7.5)
                if STORAGE_DIR.exists():
                    for root, _, files in os.walk(STORAGE_DIR):
                        for file in files:
                            full_p = Path(root) / file
                            rel_p = full_p.relative_to(STORAGE_DIR.parent)
                            zipf.write(full_p, arcname=str(rel_p))

            session = current_session()
            log_audit("BACKUP_CREATED", f"Backup realizado com sucesso: {backup_filename}", session.user_id, session.username)
            return True, str(backup_filepath)
        except Exception as e:
            return False, f"Falha ao gerar backup: {str(e)}"

    @staticmethod
    def restore_backup(zip_filepath: str) -> Tuple[bool, str]:
        """
        Restore system state from a backup zip.
        Creates a safety snapshot before replacing current database.
        """
        try:
            zip_path = Path(zip_filepath)
            if not zip_path.exists() or not zipfile.is_zipfile(zip_path):
                return False, "Arquivo de backup inválido ou não encontrado."

            # Safety backup first
            safety_ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            safety_file = BACKUPS_DIR / f"pre_restore_safety_{safety_ts}.db"
            if DB_PATH.exists():
                shutil.copy2(DB_PATH, safety_file)

            with zipfile.ZipFile(zip_path, "r") as zipf:
                namelist = zipf.namelist()
                if "tatoolog.db" not in namelist:
                    return False, "O arquivo selecionado não contém um banco de dados válido do Tatoolog."

                # Extract database
                zipf.extract("tatoolog.db", path=DB_PATH.parent)

                # Extract attachments and photos storage if present
                for member in namelist:
                    if member.startswith("attachments/"):
                        zipf.extract(member, path=ATTACHMENTS_DIR.parent)
                    elif member.startswith("storage/"):
                        zipf.extract(member, path=STORAGE_DIR.parent)

            session = current_session()
            log_audit("BACKUP_RESTORED", f"Backup restaurado a partir de {zip_path.name}", session.user_id, session.username)
            return True, "Backup restaurado com sucesso! Reinicie o sistema para carregar todas as informações."
        except Exception as e:
            return False, f"Erro na restauração do backup: {str(e)}"

    @staticmethod
    def list_backups() -> List[Path]:
        """List existing backups sorted by creation date."""
        if not BACKUPS_DIR.exists():
            return []
        files = list(BACKUPS_DIR.glob("*.zip"))
        files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
        return files

