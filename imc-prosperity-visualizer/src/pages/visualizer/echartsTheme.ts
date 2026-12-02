export interface ThemeColors {
  text: string;
  muted: string;
  grid: string;
  axis: string;
  crosshair: string;
  accent: string;
  tooltipBg: string;
  tooltipBorder: string;
  sliderFiller: string;
  sliderBg: string;
}

export function getThemeColors(colorScheme: 'light' | 'dark'): ThemeColors {
  if (colorScheme === 'dark') {
    return {
      text: '#e8eaed',
      muted: '#9aa0a6',
      grid: '#2a2d31',
      axis: '#5a5f66',
      crosshair: '#aaaaaa',
      accent: '#5b9cf5',
      tooltipBg: 'rgba(22,24,28,0.94)',
      tooltipBorder: '#3a3d41',
      sliderFiller: 'rgba(91,156,245,0.18)',
      sliderBg: 'rgba(255,255,255,0.04)',
    };
  }
  return {
    text: '#1f2328',
    muted: '#656d76',
    grid: '#eaecef',
    axis: '#c2c7cf',
    crosshair: '#5a5f66',
    accent: '#2f7dd7',
    tooltipBg: 'rgba(255,255,255,0.98)',
    tooltipBorder: '#d0d7de',
    sliderFiller: 'rgba(47,125,215,0.16)',
    sliderBg: 'rgba(0,0,0,0.03)',
  };
}
