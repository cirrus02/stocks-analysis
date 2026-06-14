export const baseUrl = 'https://pro.colfinancial.com/test/charting';
export const watchlistBaseUrl = 'https://pro.colfinancial.com/test/accounts/classic';
export const contextValue = 'cGKGGnqpv8pmCqHRuEDAXUna9lxImsgc';
// export const socketUrl = 'wss:172.16.64.55/ws'
export const socketUrl = 'wss://pro.colfinancial.com/websocket'
// export const socketUrl = 'wss://pro.colfinancial.com/socket-test'



export const configurationData = {
  exchanges: ['PSE'],
  supported_resolutions: ['1','3','5', '15', '30' ,'45', '60','120','180', '240','1D', '1W', '1M'],
  currency_codes: ['PHP'],
  symbols_types: [
    { name: 'All', value: 'all' },
    { name: 'Index', value: 'index' },
  ],
};

export const stockSymbolTemplate = {
  name: '',
  ticker: '',
  description: '',
  type: 'stock',
  session: '0530-1200,1300-1500',
  session_holidays: '', // ? Missing
  corrections: '', // ? Missing
  exchange: 'PSE',
  listed_exchange: 'PSE',
  timezone: 'Asia/Taipei',
  format: 'price',
  minmov: 1, // fluctuation * 100
  pricescale: 100, // ? Missing
  minmove2: 0,
  fractional: false,
  has_intraday: true,
  intraday_multipliers: ['1', '15'], // TODO - Check
  has_seconds: false,
  seconds_multipliers: [],
  has_ticks: false,
  has_daily: true,
  daily_multipliers: ['1'],
  has_weekly_and_monthly: false,
  weekly_multipliers: ['1'],
  monthly_multipliers: ['1'],

  has_no_volume: false,
  visible_plots_set: 'ohlcv',
  volume_precision: 0,
  data_status: '',
  expired: false,
  // expiration_date: '',
  sector: '',
  industry: '',
  original_currency_code: '',
  currency_code: '',
  original_unit_id: '', // TODO
  unit_id: '', // TODO
  unit_conversion_types: '', // TODO
};

export const indexSymbolTemplate = {
  type: 'index', // Or index
  session: '0930-1200,1300-1500', // TODO - Check
  session_holidays: '', // ? Missing
  corrections: '', // ? Missing
  exchange: 'PSE',
  listed_exchange: 'PSE',
  timezone: 'Asia/Taipei',
  format: 'price',
  minmov: 1,
  pricescale: 100,
  minmove2: 0,
  fractional: false,
  has_intraday: true,
  intraday_multipliers: ['1', '15'], // TODO - Check
  has_seconds: false,
  seconds_multipliers: [],
  has_ticks: false,
  has_daily: true,
  daily_multipliers: ['1'],
  has_weekly_and_monthly: false,
  weekly_multipliers: ['1'],
  monthly_multipliers: ['1'],
  has_no_volume: false,
  visible_plots_set: 'ohlc', // TODO - Ask
  volume_precision: 0,
  data_status: '',
  expired: false,
  sector: '',
  industry: '',
  original_unit_id: '', // TODO
  unit_id: '', // TODO
  unit_conversion_types: '', // TODO
};
