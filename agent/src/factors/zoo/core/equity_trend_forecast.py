"""Independent point-in-time combination of native normalized MAs and slopes."""
import numpy as np

__alpha_meta__ = {'id': 'core_equity_trend_forecast',
 'nickname': 'Lagged cross-sectional moving-average trend forecast',
 'theme': ['momentum', 'reversal'],
 'formula_latex': '\\sum_{L\\in\\{3,5,10,20,50,100,200,400,600,800,1000\\}}\\overline{\\beta}_{L,t-12:t-1}(MA_{L,t}/P_t)',
 'columns_required': ['close'],
 'extras_required': ['trend_ma_3',
                     'trend_beta_3',
                     'trend_ma_5',
                     'trend_beta_5',
                     'trend_ma_10',
                     'trend_beta_10',
                     'trend_ma_20',
                     'trend_beta_20',
                     'trend_ma_50',
                     'trend_beta_50',
                     'trend_ma_100',
                     'trend_beta_100',
                     'trend_ma_200',
                     'trend_beta_200',
                     'trend_ma_400',
                     'trend_beta_400',
                     'trend_ma_600',
                     'trend_beta_600',
                     'trend_ma_800',
                     'trend_beta_800',
                     'trend_ma_1000',
                     'trend_beta_1000'],
 'universe': ['equity_us'],
 'frequency': ['1M'],
 'min_warmup_bars': 0,
 'decay_horizon': 21,
 'stage': 'research',
 'notes': 'Local independently implemented pinned OpenSourceAP TrendFactor arithmetic. Native '
          'trend_ma_inputs owns split-unit prices/partial contiguous observed windows and nonordinary-event '
          'guards;native quantlib trend_forecast owns cross-sectionalOLS plus intercept and '
          'prior12calendar-row mature slope averages. Registry combines currentMAand admitted coefficients '
          'only;future target is never a required current prediction dependency. Modeltraining uses price '
          'returns excluding cash dividends,fixed2022US495price>=5,not CRSPtotal-return/NYSEsizefilter '
          'replication. Source GPLv2code is inspected only,not copied/imported/executed. No funded returns '
          'or portfolio sizing in this formula.'}


def compute(panel):
    terms = []
    for length in (3, 5, 10, 20, 50, 100, 200, 400, 600, 800, 1000):
        ma, beta = panel[f"trend_ma_{length}"], panel[f"trend_beta_{length}"]
        valid = np.isfinite(ma) & ma.gt(0) & np.isfinite(beta)
        terms.append((ma * beta).where(valid))
    result = terms[0]
    for term in terms[1:]:
        result = result + term
    return result.replace([np.inf, -np.inf], np.nan)
