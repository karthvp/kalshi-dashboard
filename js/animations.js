/* ===========================================
   Kalshi Dashboard - Animations Module
   =========================================== */

/**
 * CountUpAnimation - Animate numbers counting up
 */
class CountUpAnimation {
  constructor(element, options = {}) {
    this.element = typeof element === 'string' ? document.querySelector(element) : element;
    this.startValue = options.startValue || 0;
    this.endValue = options.endValue || 0;
    this.duration = options.duration || 2000;
    this.decimals = options.decimals || 0;
    this.prefix = options.prefix || '';
    this.suffix = options.suffix || '';
    this.easing = options.easing || this.easeOutCubic;
    this.separator = options.separator || ',';
    this.onComplete = options.onComplete || null;
  }

  easeOutCubic(t) {
    return 1 - Math.pow(1 - t, 3);
  }

  easeOutExpo(t) {
    return t === 1 ? 1 : 1 - Math.pow(2, -10 * t);
  }

  formatNumber(value) {
    const fixed = value.toFixed(this.decimals);
    const parts = fixed.split('.');
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, this.separator);
    return this.prefix + parts.join('.') + this.suffix;
  }

  start() {
    if (!this.element) return;

    const startTime = performance.now();
    const range = this.endValue - this.startValue;

    const animate = (currentTime) => {
      const elapsed = currentTime - startTime;
      const progress = Math.min(elapsed / this.duration, 1);
      const easedProgress = this.easing(progress);
      const currentValue = this.startValue + (range * easedProgress);

      this.element.textContent = this.formatNumber(currentValue);

      if (progress < 1) {
        requestAnimationFrame(animate);
      } else if (this.onComplete) {
        this.onComplete();
      }
    };

    requestAnimationFrame(animate);
  }

  static create(element, endValue, options = {}) {
    const counter = new CountUpAnimation(element, { endValue, ...options });
    counter.start();
    return counter;
  }
}

/**
 * StaggerAnimation - Animate elements with staggered delays
 */
class StaggerAnimation {
  constructor(selector, options = {}) {
    this.elements = document.querySelectorAll(selector);
    this.delay = options.delay || 50;
    this.animation = options.animation || 'fadeInUp';
    this.duration = options.duration || 500;
    this.easing = options.easing || 'ease-out';
  }

  start() {
    this.elements.forEach((el, index) => {
      el.style.opacity = '0';
      el.style.animation = 'none';

      setTimeout(() => {
        el.style.animation = `${this.animation} ${this.duration}ms ${this.easing} forwards`;
      }, index * this.delay);
    });
  }

  static animate(selector, options = {}) {
    const stagger = new StaggerAnimation(selector, options);
    stagger.start();
    return stagger;
  }
}

/**
 * ProgressRingAnimation - Animate circular progress rings
 */
class ProgressRingAnimation {
  constructor(element, options = {}) {
    this.element = typeof element === 'string' ? document.querySelector(element) : element;
    this.value = options.value || 0;
    this.duration = options.duration || 1500;
    this.size = options.size || 80;
    this.strokeWidth = options.strokeWidth || 8;
    this.color = options.color || '#6366f1';
    this.bgColor = options.bgColor || 'rgba(148, 163, 184, 0.2)';
  }

  render() {
    if (!this.element) return;

    const radius = (this.size - this.strokeWidth) / 2;
    const circumference = radius * 2 * Math.PI;
    const offset = circumference - (this.value / 100) * circumference;

    this.element.innerHTML = `
      <svg width="${this.size}" height="${this.size}" class="progress-ring">
        <circle
          class="progress-ring-bg"
          stroke="${this.bgColor}"
          stroke-width="${this.strokeWidth}"
          fill="transparent"
          r="${radius}"
          cx="${this.size / 2}"
          cy="${this.size / 2}"
        />
        <circle
          class="progress-ring-value"
          stroke="${this.color}"
          stroke-width="${this.strokeWidth}"
          stroke-linecap="round"
          fill="transparent"
          r="${radius}"
          cx="${this.size / 2}"
          cy="${this.size / 2}"
          style="
            stroke-dasharray: ${circumference} ${circumference};
            stroke-dashoffset: ${circumference};
            transform: rotate(-90deg);
            transform-origin: 50% 50%;
            transition: stroke-dashoffset ${this.duration}ms ease-out;
          "
        />
      </svg>
      <div class="progress-ring-label" style="
        position: absolute;
        inset: 0;
        display: flex;
        align-items: center;
        justify-content: center;
        font-family: var(--font-mono);
        font-weight: 700;
        font-size: ${this.size / 4}px;
      ">${this.value.toFixed(0)}%</div>
    `;

    this.element.style.position = 'relative';
    this.element.style.width = `${this.size}px`;
    this.element.style.height = `${this.size}px`;

    // Trigger animation
    requestAnimationFrame(() => {
      const circle = this.element.querySelector('.progress-ring-value');
      if (circle) {
        circle.style.strokeDashoffset = offset;
      }
    });
  }

  static create(element, value, options = {}) {
    const ring = new ProgressRingAnimation(element, { value, ...options });
    ring.render();
    return ring;
  }
}

/**
 * TypewriterAnimation - Animate text typing effect
 */
class TypewriterAnimation {
  constructor(element, options = {}) {
    this.element = typeof element === 'string' ? document.querySelector(element) : element;
    this.text = options.text || this.element?.textContent || '';
    this.speed = options.speed || 50;
    this.delay = options.delay || 0;
    this.cursor = options.cursor || true;
    this.onComplete = options.onComplete || null;
  }

  start() {
    if (!this.element) return;

    this.element.textContent = '';
    if (this.cursor) {
      this.element.classList.add('typewriter-cursor');
    }

    let index = 0;

    const type = () => {
      if (index < this.text.length) {
        this.element.textContent += this.text.charAt(index);
        index++;
        setTimeout(type, this.speed);
      } else {
        if (this.cursor) {
          setTimeout(() => {
            this.element.classList.remove('typewriter-cursor');
          }, 1000);
        }
        if (this.onComplete) {
          this.onComplete();
        }
      }
    };

    setTimeout(type, this.delay);
  }
}

/**
 * ScrollReveal - Animate elements on scroll into view
 */
class ScrollReveal {
  constructor(options = {}) {
    this.selector = options.selector || '[data-reveal]';
    this.threshold = options.threshold || 0.1;
    this.rootMargin = options.rootMargin || '0px';

    this.init();
  }

  init() {
    const observer = new IntersectionObserver((entries) => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          const el = entry.target;
          const animation = el.dataset.reveal || 'fadeInUp';
          const delay = el.dataset.revealDelay || 0;

          setTimeout(() => {
            el.classList.add('animate-' + animation);
            el.classList.add('revealed');
          }, parseInt(delay));

          observer.unobserve(el);
        }
      });
    }, {
      threshold: this.threshold,
      rootMargin: this.rootMargin
    });

    document.querySelectorAll(this.selector).forEach(el => {
      el.style.opacity = '0';
      observer.observe(el);
    });
  }
}

/**
 * Ripple Effect - Material design ripple on click
 */
class RippleEffect {
  constructor(selector = '.btn') {
    this.selector = selector;
    this.init();
  }

  init() {
    document.addEventListener('click', (e) => {
      const target = e.target.closest(this.selector);
      if (!target) return;

      const rect = target.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;

      const ripple = document.createElement('span');
      ripple.className = 'ripple-effect';
      ripple.style.cssText = `
        position: absolute;
        border-radius: 50%;
        background: rgba(255, 255, 255, 0.3);
        transform: scale(0);
        animation: ripple 0.6s ease-out;
        pointer-events: none;
        left: ${x}px;
        top: ${y}px;
        width: 100px;
        height: 100px;
        margin-left: -50px;
        margin-top: -50px;
      `;

      target.style.position = 'relative';
      target.style.overflow = 'hidden';
      target.appendChild(ripple);

      ripple.addEventListener('animationend', () => {
        ripple.remove();
      });
    });

    // Add ripple keyframes
    if (!document.getElementById('ripple-styles')) {
      const style = document.createElement('style');
      style.id = 'ripple-styles';
      style.textContent = `
        @keyframes ripple {
          to { transform: scale(4); opacity: 0; }
        }
      `;
      document.head.appendChild(style);
    }
  }
}

/**
 * Parallax - Simple parallax effect for backgrounds
 */
class Parallax {
  constructor(selector = '[data-parallax]') {
    this.elements = document.querySelectorAll(selector);
    this.init();
  }

  init() {
    if (this.elements.length === 0) return;

    window.addEventListener('scroll', () => {
      const scrollY = window.scrollY;

      this.elements.forEach(el => {
        const speed = parseFloat(el.dataset.parallax) || 0.5;
        const yPos = -(scrollY * speed);
        el.style.transform = `translate3d(0, ${yPos}px, 0)`;
      });
    });
  }
}

/**
 * Initialize all animations
 */
function initAnimations() {
  // Initialize scroll reveal
  new ScrollReveal();

  // Initialize ripple effect on buttons
  new RippleEffect('.btn, .pill, .card');

  // Initialize parallax
  new Parallax();

  // Add typewriter cursor styles
  if (!document.getElementById('typewriter-styles')) {
    const style = document.createElement('style');
    style.id = 'typewriter-styles';
    style.textContent = `
      .typewriter-cursor::after {
        content: '|';
        animation: blink 1s step-end infinite;
      }
      @keyframes blink {
        50% { opacity: 0; }
      }
    `;
    document.head.appendChild(style);
  }
}

// Auto-initialize on DOM ready
document.addEventListener('DOMContentLoaded', initAnimations);

// Export for use in other modules
window.CountUpAnimation = CountUpAnimation;
window.StaggerAnimation = StaggerAnimation;
window.ProgressRingAnimation = ProgressRingAnimation;
window.TypewriterAnimation = TypewriterAnimation;
window.ScrollReveal = ScrollReveal;
