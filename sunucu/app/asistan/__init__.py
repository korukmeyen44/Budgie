"""Budgie çoklu ajan finansal asistan paketi."""

from ..ayarlar import ayarlar
from .gunluk import asistan_gunluklemesini_yapilandir

asistan_gunluklemesini_yapilandir(ayarlar.asistan_log_seviyesi)
