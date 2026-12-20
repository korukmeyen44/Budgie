"""LangGraph SQLite checkpoint bağlantısı ve thread temizlik yöneticisi."""

from pathlib import Path
import sqlite3
import threading

from langgraph.checkpoint.sqlite import SqliteSaver


class CheckpointYoneticisi:
    """Ayrı SQLite dosyasında LangGraph checkpoint durumunu yönetir."""

    def __init__(self, db_yolu: str | Path) -> None:
        self.db_yolu = str(db_yolu)
        if self.db_yolu != ":memory:":
            Path(self.db_yolu).parent.mkdir(parents=True, exist_ok=True)
        self._kilit = threading.RLock()
        self._baglanti = sqlite3.connect(self.db_yolu, check_same_thread=False)
        self._saver = SqliteSaver(self._baglanti)
        self._kapali = False
        with self._kilit:
            self._saver.setup()

    @property
    def saver(self) -> SqliteSaver:
        """LangGraph graf derlemesinde kullanılacak SqliteSaver örneğini döndürür."""
        return self._saver

    def thread_sil(self, thread_id: str) -> None:
        """Tek bir oturuma (thread_id) ait tüm checkpoint ve write kayıtlarını siler."""
        self.threadleri_sil([thread_id])

    def threadleri_sil(self, thread_ids: list[str]) -> None:
        """Verilen thread_id listesine ait tüm checkpoint ve write kayıtlarını siler."""
        temiz_ids = [str(tid) for tid in thread_ids if tid]
        if not temiz_ids:
            return

        with self._kilit:
            for tid in temiz_ids:
                if hasattr(self._saver, "delete_thread"):
                    self._saver.delete_thread(tid)

                saver_kilidi = getattr(self._saver, "lock", None)
                if saver_kilidi is not None:
                    with saver_kilidi:
                        self._tablolar_temizle(tid)
                else:
                    self._tablolar_temizle(tid)

    def _tablolar_temizle(self, thread_id: str) -> None:
        """Eski SqliteSaver sürümlerine karşı ek güvenlik için tabloları doğrudan temizler."""
        imlec = self._baglanti.cursor()
        try:
            for tablo in ("checkpoints", "writes"):
                imlec.execute(
                    f"DELETE FROM {tablo} WHERE thread_id = ?",
                    (thread_id,),
                )
            self._baglanti.commit()
        finally:
            imlec.close()

    def kapat(self) -> None:
        """Altta yatan SQLite bağlantısını güvenli biçimde kapatır."""
        with self._kilit:
            if not self._kapali:
                self._baglanti.close()
                self._kapali = True
