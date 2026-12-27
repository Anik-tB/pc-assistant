import { createTheme } from '@mui/material/styles'

export const theme = createTheme({
  cssVariables: { colorSchemeSelector: 'media' },
  colorSchemes: {
    light: {
      palette: {
        primary: { main: '#1f6fca' },
        success: { main: '#0a7d1c' },
        warning: { main: '#9a6200' },
        error: { main: '#c62828' },
        background: { default: '#f4f6f9', paper: '#ffffff' },
      },
    },
    dark: {
      palette: {
        primary: { main: '#5aa7f5' },
        success: { main: '#4fd062' },
        warning: { main: '#fbb315' },
        error: { main: '#ff7b7b' },
        background: { default: '#0e1420', paper: '#161e2c' },
      },
    },
  },
  shape: { borderRadius: 10 },
  typography: {
    fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
    button: { textTransform: 'none', fontWeight: 600 },
    h6: { fontSize: '1rem', fontWeight: 650 },
  },
  components: {
    MuiPaper: { defaultProps: { variant: 'outlined' }, styleOverrides: { root: { backgroundImage: 'none' } } },
  },
})

/** Colors of the two lines, checked for color blindness on both backgrounds. */
export const SERIES = { light: { cpu: '#257de0', ram: '#f47230' }, dark: { cpu: '#338ced', ram: '#e76624' } }
