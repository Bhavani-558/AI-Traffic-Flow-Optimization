import { createTheme } from '@mui/material/styles';

export const THEME_COLORS = {
  primary: '#123B70',
  primaryHover: '#0B2A50',
  heading: '#163A63',
  accent: '#1E40AF',
  selectedBg: '#123B70',
  selectedText: '#FFFFFF',
  selectedBorder: '#1E40AF',
  subtleHoverBg: '#EDF2F7',
  pageBg: '#F5F7FA',
  cardBg: '#FFFFFF',
  border: '#DCE3EC',
  textPrimary: '#163A63',
  textBody: '#334155',
  textMuted: '#64748B',
  success: '#16A34A',
  successDark: '#15803D',
  error: '#DC2626',
  warning: '#D97706',
};

const theme = createTheme({
  palette: {
    mode: 'light',
    primary: {
      main: THEME_COLORS.primary,
      dark: THEME_COLORS.primaryHover,
      light: THEME_COLORS.accent,
      contrastText: '#FFFFFF',
    },
    secondary: {
      main: THEME_COLORS.accent,
      dark: THEME_COLORS.primary,
      contrastText: '#FFFFFF',
    },
    success: {
      main: THEME_COLORS.success,
      dark: THEME_COLORS.successDark,
      contrastText: '#FFFFFF',
    },
    warning: {
      main: THEME_COLORS.warning,
      contrastText: '#FFFFFF',
    },
    error: {
      main: THEME_COLORS.error,
      contrastText: '#FFFFFF',
    },
    info: {
      main: THEME_COLORS.accent,
      contrastText: '#FFFFFF',
    },
    background: {
      default: THEME_COLORS.pageBg,
      paper: THEME_COLORS.cardBg,
    },
    text: {
      primary: THEME_COLORS.heading,
      secondary: THEME_COLORS.textMuted,
    },
    divider: THEME_COLORS.border,
  },
  shape: {
    borderRadius: 8,
  },
  typography: {
    h4: {
      color: THEME_COLORS.heading,
      fontWeight: 700,
    },
    h5: {
      color: THEME_COLORS.heading,
      fontWeight: 700,
    },
    h6: {
      color: THEME_COLORS.heading,
      fontWeight: 700,
    },
    subtitle1: {
      color: THEME_COLORS.heading,
    },
    subtitle2: {
      color: THEME_COLORS.heading,
    },
  },
  components: {
    MuiAppBar: {
      styleOverrides: {
        root: {
          backgroundColor: THEME_COLORS.primary,
          color: '#FFFFFF',
          borderBottom: `1px solid ${THEME_COLORS.primaryHover}`,
          boxShadow: '0 1px 3px rgba(15, 23, 42, 0.10)',
          '& .MuiTypography-root': {
            color: '#FFFFFF',
          },
          '& .MuiSvgIcon-root': {
            color: '#FFFFFF',
          },
        },
      },
    },
    MuiDrawer: {
      styleOverrides: {
        paper: {
          backgroundColor: THEME_COLORS.cardBg,
          borderRight: `1px solid ${THEME_COLORS.border}`,
        },
      },
    },
    MuiCard: {
      styleOverrides: {
        root: {
          backgroundColor: THEME_COLORS.cardBg,
          borderColor: THEME_COLORS.border,
          borderRadius: 10,
          boxShadow: '0 1px 3px rgba(15, 23, 42, 0.05)',
        },
      },
    },
    MuiPaper: {
      styleOverrides: {
        outlined: {
          borderColor: THEME_COLORS.border,
        },
      },
    },
    MuiButton: {
      styleOverrides: {
        root: {
          textTransform: 'none',
          fontWeight: 600,
          borderRadius: 6,
          transition: 'background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease',
        },
        containedPrimary: {
          backgroundColor: THEME_COLORS.primary,
          color: '#FFFFFF',
          '&:hover': {
            backgroundColor: THEME_COLORS.primaryHover,
          },
        },
        outlinedPrimary: {
          borderColor: THEME_COLORS.border,
          color: THEME_COLORS.primary,
          '&:hover': {
            borderColor: THEME_COLORS.primary,
            backgroundColor: THEME_COLORS.subtleHoverBg,
          },
        },
        textPrimary: {
          color: THEME_COLORS.primary,
          '&:hover': {
            backgroundColor: THEME_COLORS.subtleHoverBg,
          },
        },
      },
    },
    MuiListItemButton: {
      styleOverrides: {
        root: {
          borderRadius: 6,
          transition: 'background-color 0.15s ease, color 0.15s ease',
          '&:hover': {
            backgroundColor: THEME_COLORS.subtleHoverBg,
          },
          '&.Mui-selected': {
            backgroundColor: THEME_COLORS.primary,
            color: '#FFFFFF',
            '& .MuiListItemIcon-root': {
              color: '#FFFFFF',
            },
            '& .MuiListItemText-primary': {
              color: '#FFFFFF',
              fontWeight: 700,
            },
            '&:hover': {
              backgroundColor: THEME_COLORS.primaryHover,
            },
          },
        },
      },
    },
    MuiMenuItem: {
      styleOverrides: {
        root: {
          borderRadius: 6,
          transition: 'background-color 0.15s ease, color 0.15s ease',
          '&:hover': {
            backgroundColor: THEME_COLORS.subtleHoverBg,
          },
          '&.Mui-selected': {
            backgroundColor: THEME_COLORS.primary,
            color: '#FFFFFF',
            '& .MuiTypography-root': {
              color: '#FFFFFF',
            },
            '& .MuiSvgIcon-root': {
              color: '#FFFFFF',
            },
            '&:hover': {
              backgroundColor: THEME_COLORS.primaryHover,
            },
          },
        },
      },
    },
    MuiAutocomplete: {
      styleOverrides: {
        option: {
          '&.Mui-focused': {
            backgroundColor: THEME_COLORS.subtleHoverBg,
          },
          '&[aria-selected="true"]': {
            backgroundColor: `${THEME_COLORS.primary} !important`,
            color: '#FFFFFF',
            '& .MuiTypography-root': {
              color: '#FFFFFF',
            },
            '& .MuiSvgIcon-root': {
              color: '#FFFFFF',
            },
          },
          '&[aria-selected="true"].Mui-focused': {
            backgroundColor: `${THEME_COLORS.primaryHover} !important`,
          },
        },
      },
    },
    MuiTab: {
      styleOverrides: {
        root: {
          textTransform: 'none',
          fontWeight: 600,
          '&.Mui-selected': {
            backgroundColor: THEME_COLORS.primary,
            color: '#FFFFFF',
            '& .MuiSvgIcon-root': {
              color: '#FFFFFF',
            },
          },
        },
      },
    },
    MuiToggleButton: {
      styleOverrides: {
        root: {
          textTransform: 'none',
          fontWeight: 600,
          borderColor: THEME_COLORS.border,
          color: THEME_COLORS.textBody,
          '&.Mui-selected': {
            backgroundColor: THEME_COLORS.primary,
            color: '#FFFFFF',
            borderColor: THEME_COLORS.primary,
            '& .MuiSvgIcon-root': {
              color: '#FFFFFF',
            },
            '&:hover': {
              backgroundColor: THEME_COLORS.primaryHover,
            },
          },
        },
      },
    },
    MuiCheckbox: {
      styleOverrides: {
        root: {
          '&.Mui-checked, &.MuiCheckbox-indeterminate': {
            color: THEME_COLORS.primary,
          },
        },
      },
    },
    MuiRadio: {
      styleOverrides: {
        root: {
          '&.Mui-checked': {
            color: THEME_COLORS.primary,
          },
        },
      },
    },
    MuiOutlinedInput: {
      styleOverrides: {
        root: {
          borderRadius: 6,
          backgroundColor: THEME_COLORS.cardBg,
          '& .MuiOutlinedInput-notchedOutline': {
            borderColor: THEME_COLORS.border,
          },
          '&:hover .MuiOutlinedInput-notchedOutline': {
            borderColor: THEME_COLORS.selectedBorder,
          },
          '&.Mui-focused .MuiOutlinedInput-notchedOutline': {
            borderColor: THEME_COLORS.primary,
          },
        },
      },
    },
    MuiInputLabel: {
      styleOverrides: {
        root: {
          '&.Mui-focused': {
            color: THEME_COLORS.primary,
          },
        },
      },
    },
    MuiSlider: {
      styleOverrides: {
        root: {
          color: THEME_COLORS.primary,
        },
      },
    },
    MuiLinearProgress: {
      styleOverrides: {
        colorPrimary: {
          backgroundColor: THEME_COLORS.subtleHoverBg,
          '& .MuiLinearProgress-bar': {
            backgroundColor: THEME_COLORS.primary,
          },
        },
      },
    },
    MuiChip: {
      styleOverrides: {
        filledPrimary: {
          backgroundColor: THEME_COLORS.primary,
          color: '#FFFFFF',
          '& .MuiChip-icon': {
            color: '#FFFFFF',
          },
        },
      },
    },
    MuiLink: {
      styleOverrides: {
        root: {
          color: THEME_COLORS.accent,
          '&:hover': {
            color: THEME_COLORS.primaryHover,
          },
        },
      },
    },
  },
});

export default theme;
