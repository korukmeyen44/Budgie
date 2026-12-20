"""LangGraph SQLite checkpoint bağlantısı ve thread temizlik yöneticisi."""

import logging
from pathlib import Path
import sqlite3
import threading
import time

from langgraph.checkpoint.sqlite import SqliteSaver

from .gunluk import olay_logla
from .hatalar import AsistanDepolamaHatasi

logger = logging.getLogger(__name__)


class CheckpointYoneticisi:
    """Ayrı SQLite dosyasında LangGraph checkpoint durumunu yönetir."""

    def __init__(self, db_yolu: str | Path) -> None:
        bas = time.monotonic()
        self.db_yolu = str(db_yolu)
        self._kilit = threading.RLock()
        self._kapali = False
        self._baglanti: sqlite3.Connection | None = None
        try:
            if self.db_yolu != ":memory:":
                Path(self.db_yolu).parent.mkdir(parents=True, exist_ok=True)
            self._baglanti = sqlite3.connect(
                self.db_yolu,
                check_same_thread=False,
                timeout=10.0,
            )
            self._saver = SqliteSaver(self._baglanti)
            with self._kilit:
                self._saver.setup()
        except Exception as hata:
            if self._baglanti is not None:
                try:
                    self._baglanti.close()
                except sqlite3.Error:
                    pass
                self._baglanti = None
            olay_logla(
                logger,
                logging.ERROR,
                "checkpoint_baslatma_hatasi",
                "Checkpoint veritabanı başlatılamadı.",
                exc_info=True,
                db_yolu=self.db_yolu,
                hata_turu=type(hata).__name__,
            )
            raise AsistanDepolamaHatasi(
                "Asistan checkpoint veritabanı başlatılamadı.",
                detay=str(hata),
            ) from hata

        sure_ms = int((time.monotonic() - bas) * 1000)
        olay_logla(
            logger,
            logging.INFO,
            "checkpoint_hazir",
            "Checkpoint veritabanı hazır.",
            db_yolu=self.db_yolu,
            sure_ms=sure_ms,
        )

    def _acik_oldugunu_dogrula(self) -> None:
        if self._kapali or self._baglanti is None:
            olay_logla(
                logger,
                logging.ERROR,
                "checkpoint_kapali_erisim",
                "Kapalı checkpoint veritabanına erişim denendi.",
                db_yolu=self.db_yolu,
            )
            raise AsistanDepolamaHatasi("Checkpoint veritabanı bağlantısı kapalı.")

    @property
    def saver(self) -> SqliteSaver:
        """LangGraph graf derlemesinde kullanılacak SqliteSaver örneğini döndürür."""
        self._acik_oldugunu_dogrula()
        return self._saver

    def thread_sil(self, thread_id: str) -> None:
        """Tek bir oturuma (thread_id) ait tüm checkpoint ve write kayıtlarını siler."""
        self.threadleri_sil([thread_id])

    def threadleri_sil(self, thread_ids: list[str]) -> None:
        """Verilen thread_id listesine ait tüm checkpoint ve write kayıtlarını siler."""
        temiz_ids = [str(tid) for tid in thread_ids if tid]
        if not temiz_ids:
            return

        self._acik_oldugunu_dogrula()
        bas = time.monotonic()
        silinen_satir = 0
        olay_logla(
            logger,
            logging.DEBUG,
            "checkpoint_thread_silme_basladi",
            "Checkpoint thread kayıtları siliniyor.",
            thread_sayisi=len(temiz_ids),
        )

        with self._kilit:
            for tid in temiz_ids:
                try:
                    if hasattr(self._saver, "delete_thread"):
                        self._saver.delete_thread(tid)

                    saver_kilidi = getattr(self._saver, "lock", None)
                    if saver_kilidi is not None:
                        with saver_kilidi:
                            silinen_satir += self._tablolar_temizle(tid)
                    else:
                        silinen_satir += self._tablolar_temizle(tid)
                except Exception as hata:
                    if self._baglanti is not None:
                        try:
                            self._baglanti.rollback()
                        except sqlite3.Error:
                            pass
                    olay_logla(
                        logger,
                        logging.ERROR,
                        "checkpoint_thread_silme_hatasi",
                        "Oturum checkpoint kayıtları silinemedi.",
                        exc_info=True,
                        thread_id=tid,
                        hata_turu=type(hata).__name__,
                    )
                    raise AsistanDepolamaHatasi(
                        "Oturum checkpoint kayıtları silinemedi.",
                        detay=str(hata),
                    ) from hata

        sure_ms = int((time.monotonic() - bas) * 1000)
        olay_logla(
            logger,
            logging.INFO,
            "checkpoint_thread_silindi",
            "Checkpoint thread kayıtları temizlendi.",
            thread_sayisi=len(temiz_ids),
            silinen_satir=silinen_satir,
            sure_ms=sure_ms,
        )

    def _tablolar_temizle(self, thread_id: str) -> int:
        """Eski SqliteSaver sürümlerine karşı ek güvenlik için tabloları doğrudan temizler."""
        assert self._baglanti is not None
        imlec = self._baglanti.cursor()
        toplam_silinen = 0
        try:
            for tablo in ("checkpoints", "writes"):
                imlec.execute(
                    f"DELETE FROM {tablo} WHERE thread_id = ?",
                    (thread_id,),
                )
                if imlec.rowcount and imlec.rowcount > 0:
                    toplam_silinen += imlec.rowcount
            self._baglanti.commit()
            return toplam_silinen
        finally:
            imlec.close()

    def kapat(self) -> None:
        """Altta yatan SQLite bağlantısını güvenli biçimde kapatır."""
        with self._kilit:
            if not self._kapali:
                olay_logla(
                    logger,
                    logging.INFO,
                    "checkpoint_kapatiliyor",
                    "Checkpoint veritabanı bağlantısı kapatılıyor.",
                    db_yolu=self.db_yolu,
                )
                if self._baglanti is not None:
                    try:
                        self._baglanti.close()
                    except sqlite3.Error:
                        olay_logla(
                            logger,
                            logging.WARNING,
                            "checkpoint_kapatma_hatasi",
                            "Checkpoint veritabanı bağlantısı kapatılırken hata oluştu.",
                            exc_info=True,
                            db_yolu=self.db_yolu,
                        )
                    self._baglanti = None
                self._kapali = True
