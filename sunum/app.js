// Budgie Teknik Sunum — Etkileşimli Gezinme Denetleyicisi
(function () {
  'use strict';

  const slides = Array.from(document.querySelectorAll('.slide'));
  const total = slides.length;
  const counterEl = document.getElementById('slideCounter');
  const captionEl = document.getElementById('slideCaption');
  const progressEl = document.getElementById('progressFill');
  const prevBtn = document.getElementById('prevBtn');
  const nextBtn = document.getElementById('nextBtn');
  const notesBtn = document.getElementById('notesBtn');
  const notesDrawer = document.getElementById('notesDrawer');
  const notesText = document.getElementById('notesText');
  const notesCloseBtn = document.getElementById('notesCloseBtn');
  const overviewBtn = document.getElementById('overviewBtn');
  const overviewModal = document.getElementById('overviewModal');
  const overviewGrid = document.getElementById('overviewGrid');
  const overviewCloseBtn = document.getElementById('overviewCloseBtn');
  const fullscreenBtn = document.getElementById('fullscreenBtn');
  const lightboxModal = document.getElementById('lightboxModal');
  const lightboxImg = document.getElementById('lightboxImg');
  const lightboxTitle = document.getElementById('lightboxTitle');
  const lightboxCloseBtn = document.getElementById('lightboxCloseBtn');
  const coverLogoStage = document.getElementById('coverLogoStage');

  let currentIndex = 0;
  let coverLaunching = false;
  let coverLaunchTimer = null;

  const COVER_LAUNCH_DURATION_MS = 1050;

  function resetCoverLaunch() {
    if (coverLaunchTimer) {
      clearTimeout(coverLaunchTimer);
      coverLaunchTimer = null;
    }
    coverLaunching = false;
    coverLogoStage?.classList.remove('is-launching');
  }

  function nextSlide() {
    if (currentIndex === 0 && coverLogoStage && total > 1) {
      if (coverLaunching) {
        // İkinci kez basılırsa animasyonu beklemeden hemen 2. slayta geç
        resetCoverLaunch();
        goToSlide(1);
        return;
      }
      coverLaunching = true;
      coverLogoStage.classList.remove('is-launching');
      // Reflow ile animasyonu baştan tetikle
      void coverLogoStage.offsetWidth;
      coverLogoStage.classList.add('is-launching');
      coverLaunchTimer = setTimeout(() => {
        resetCoverLaunch();
        goToSlide(1);
      }, COVER_LAUNCH_DURATION_MS);
      return;
    }
    goToSlide(currentIndex + 1);
  }

  function pad(num) {
    return String(num).padStart(2, '0');
  }

  function readIndexFromHash() {
    const match = window.location.hash.match(/^#slayt-(\d+)$/);
    if (!match) return 0;
    const parsed = parseInt(match[1], 10) - 1;
    if (Number.isNaN(parsed)) return 0;
    return Math.max(0, Math.min(total - 1, parsed));
  }

  function getSlideTitle(slide) {
    return slide.dataset.title || `Slayt ${slides.indexOf(slide) + 1}`;
  }

  function getSlideNotes(slide) {
    const aside = slide.querySelector('.speaker-notes');
    if (aside && aside.textContent.trim()) {
      return aside.textContent.trim();
    }
    return slide.dataset.notes || 'Bu slayt için konuşmacı notu bulunmuyor.';
  }

  function buildOverview() {
    if (!overviewGrid) return;
    overviewGrid.innerHTML = '';
    slides.forEach((slide, idx) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'overview-card' + (idx === currentIndex ? ' is-current' : '');
      btn.innerHTML =
        `<div class="overview-num">${pad(idx + 1)} / ${pad(total)}</div>` +
        `<div class="overview-title"></div>`;
      btn.querySelector('.overview-title').textContent = getSlideTitle(slide);
      btn.addEventListener('click', () => {
        goToSlide(idx);
        closeOverview();
      });
      overviewGrid.appendChild(btn);
    });
  }

  function goToSlide(index, updateHash = true) {
    if (total === 0) return;
    resetCoverLaunch();
    currentIndex = Math.max(0, Math.min(total - 1, index));

    slides.forEach((slide, idx) => {
      slide.classList.toggle('is-active', idx === currentIndex);
    });

    if (counterEl) {
      counterEl.textContent = `${pad(currentIndex + 1)} / ${pad(total)}`;
    }
    if (captionEl) {
      captionEl.textContent = getSlideTitle(slides[currentIndex]);
    }
    if (progressEl) {
      progressEl.style.width = `${((currentIndex + 1) / total) * 100}%`;
    }
    if (notesText) {
      notesText.textContent = getSlideNotes(slides[currentIndex]);
    }
    if (prevBtn) prevBtn.disabled = currentIndex === 0;
    if (nextBtn) nextBtn.disabled = currentIndex === total - 1;

    if (overviewModal && overviewModal.classList.contains('is-open') && overviewGrid) {
      const cards = overviewGrid.querySelectorAll('.overview-card');
      cards.forEach((card, idx) => {
        card.classList.toggle('is-current', idx === currentIndex);
      });
    }

    if (updateHash) {
      const newHash = `#slayt-${currentIndex + 1}`;
      if (window.location.hash !== newHash) {
        history.replaceState(null, '', newHash);
      }
    }
  }

  function toggleNotes() {
    if (!notesDrawer) return;
    const isOpen = notesDrawer.classList.toggle('is-open');
    if (notesBtn) {
      notesBtn.classList.toggle('is-active', isOpen);
      notesBtn.setAttribute('aria-pressed', String(isOpen));
    }
  }

  function closeNotes() {
    if (!notesDrawer) return;
    notesDrawer.classList.remove('is-open');
    if (notesBtn) {
      notesBtn.classList.remove('is-active');
      notesBtn.setAttribute('aria-pressed', 'false');
    }
  }

  function openOverview() {
    if (!overviewModal) return;
    buildOverview();
    overviewModal.classList.add('is-open');
    if (overviewBtn) overviewBtn.classList.add('is-active');
  }

  function closeOverview() {
    if (!overviewModal) return;
    overviewModal.classList.remove('is-open');
    if (overviewBtn) overviewBtn.classList.remove('is-active');
  }

  function toggleOverview() {
    if (!overviewModal) return;
    if (overviewModal.classList.contains('is-open')) {
      closeOverview();
    } else {
      openOverview();
    }
  }

  function toggleFullscreen() {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  }

  function openLightbox(src, alt) {
    if (!lightboxModal || !lightboxImg) return;
    lightboxImg.src = src;
    lightboxImg.alt = alt;
    if (lightboxTitle) {
      lightboxTitle.textContent = alt || 'Diyagram Görünümü';
    }
    lightboxModal.classList.add('is-open');
  }

  function closeLightbox() {
    if (!lightboxModal || !lightboxImg) return;
    lightboxModal.classList.remove('is-open');
    lightboxImg.src = '';
  }

  // Opsiyonel kontrol çubuğu dinleyicileri
  prevBtn?.addEventListener('click', () => goToSlide(currentIndex - 1));
  nextBtn?.addEventListener('click', () => nextSlide());
  notesBtn?.addEventListener('click', toggleNotes);
  notesCloseBtn?.addEventListener('click', closeNotes);
  overviewBtn?.addEventListener('click', toggleOverview);
  overviewCloseBtn?.addEventListener('click', closeOverview);
  fullscreenBtn?.addEventListener('click', toggleFullscreen);
  lightboxCloseBtn?.addEventListener('click', closeLightbox);

  overviewModal?.addEventListener('click', (e) => {
    if (e.target === overviewModal) closeOverview();
  });
  lightboxModal?.addEventListener('click', (e) => {
    if (e.target === lightboxModal) closeLightbox();
  });

  // Diyagrama tıklayarak büyütme
  document.querySelectorAll('.diagram-frame').forEach((frame) => {
    frame.addEventListener('click', () => {
      const img = frame.querySelector('img');
      if (img) {
        openLightbox(img.getAttribute('src'), img.getAttribute('alt') || 'Diyagram');
      }
    });
  });

  // Klavye kısayolları
  document.addEventListener('keydown', (e) => {
    if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;

    if (e.key === 'Escape') {
      if (lightboxModal?.classList.contains('is-open')) {
        closeLightbox();
      } else if (overviewModal?.classList.contains('is-open')) {
        closeOverview();
      } else if (notesDrawer?.classList.contains('is-open')) {
        closeNotes();
      }
      return;
    }

    if (lightboxModal?.classList.contains('is-open') || overviewModal?.classList.contains('is-open')) {
      if (e.key === 'g' || e.key === 'G') {
        closeOverview();
      }
      return;
    }

    switch (e.key) {
      case 'ArrowRight':
      case 'ArrowDown':
      case 'PageDown':
      case ' ':
        e.preventDefault();
        nextSlide();
        break;
      case 'ArrowLeft':
      case 'ArrowUp':
      case 'PageUp':
        e.preventDefault();
        goToSlide(currentIndex - 1);
        break;
      case 'Home':
        e.preventDefault();
        goToSlide(0);
        break;
      case 'End':
        e.preventDefault();
        goToSlide(total - 1);
        break;
      case 'n':
      case 'N':
        e.preventDefault();
        toggleNotes();
        break;
      case 'g':
      case 'G':
        e.preventDefault();
        toggleOverview();
        break;
      case 'f':
      case 'F':
        e.preventDefault();
        toggleFullscreen();
        break;
      default:
        break;
    }
  });

  // Dokunmatik ekran kaydırma desteği
  let touchStartX = null;
  document.addEventListener(
    'touchstart',
    (e) => {
      if (e.touches.length === 1) {
        touchStartX = e.touches[0].clientX;
      }
    },
    { passive: true }
  );

  document.addEventListener(
    'touchend',
    (e) => {
      if (touchStartX === null || e.changedTouches.length !== 1) return;
      const dx = e.changedTouches[0].clientX - touchStartX;
      touchStartX = null;
      if (Math.abs(dx) > 55) {
        if (dx < 0) nextSlide();
        else goToSlide(currentIndex - 1);
      }
    },
    { passive: true }
  );

  document.addEventListener('fullscreenchange', () => {
    fullscreenBtn?.classList.toggle('is-active', Boolean(document.fullscreenElement));
  });

  window.addEventListener('hashchange', () => {
    goToSlide(readIndexFromHash(), false);
  });

  // Başlangıç
  goToSlide(readIndexFromHash(), false);
})();
