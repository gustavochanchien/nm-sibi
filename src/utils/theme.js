import { computed, ref } from 'vue';

const STORAGE_KEY = 'nm-sibi-theme';

export const theme = ref('light');
export const isPrinting = ref(false);
export const isDark = computed(() => theme.value === 'dark');
export const effectiveDark = computed(() => isDark.value && !isPrinting.value);

let initialized = false;

function applyThemeToDom(val) {
  if (typeof document === 'undefined') return;
  document.documentElement.dataset.theme = val;
  document.documentElement.style.colorScheme = val;
}

export function setTheme(next, persist = true) {
  const val = next === 'dark' ? 'dark' : 'light';
  theme.value = val;
  applyThemeToDom(val);
  if (persist && typeof localStorage !== 'undefined') {
    try {
      localStorage.setItem(STORAGE_KEY, val);
    } catch {
      // Ignore storage quota / private mode restrictions
    }
  }
}

export function toggleTheme() {
  setTheme(theme.value === 'dark' ? 'light' : 'dark', true);
}

export function initTheme() {
  if (typeof window === 'undefined') return;
  let initial = 'light';
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === 'dark' || saved === 'light') {
      initial = saved;
    } else if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
      initial = 'dark';
    }
  } catch {
    // Fallback to light
  }
  setTheme(initial, false);

  if (!initialized) {
    initialized = true;
    window.addEventListener('beforeprint', () => {
      isPrinting.value = true;
    });
    window.addEventListener('afterprint', () => {
      isPrinting.value = false;
    });
  }
}
