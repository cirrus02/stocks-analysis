// export const subscribeToSymbol = (symbol) => {
//     socket.send(
//       JSON.stringify({
//         type: 'subscribe',
//         topic: `stocks/${symbol}/market`,
//       })
//     );
//   };

//   export const unsubscribeToSymbol = (symbol) => {
//     socket.send(
//       JSON.stringify({
//         type: 'unsubscribe',
//         topic: `stocks/${symbol}/market`,
//       })
//     );
//   };

export const toTradingViewData = (quote) => {
  const symbolQuote = {
      ch: parseFloat(quote?.change),
      chp: quote?.changePercentage * 100,
      lp: parseFloat(quote?.lastPrice) || quote.currentValue,
  };
  return {
      s: 'ok',
      n: quote.code,
      v: symbolQuote,
  };
};

export const filterDataRange = ( bars, fromTimestamp, toTimestamp ) => {
  const dataWithinRange = bars.filter((x) => x.time >= fromTimestamp && x.time <= toTimestamp);

  return [...new Map(dataWithinRange.map((item) => [item.time, item])).values()];
};

export const formatTimestamp = (input) => {
  const MINIMUM_TIMESTAMP_MS = 10000000000; // TODO

  const output = parseInt(input) < MINIMUM_TIMESTAMP_MS ? parseInt(input) * 1000 : parseInt(input);

  return output;
};

export function getNumOfDaysSinceYearToDate() {
  const currentDate = new Date();
  const year = currentDate.getFullYear(); // Get the current year
  const targetDate = new Date(year, 0, 1); // January 1st of the current year
  const oneDay = 24 * 60 * 60 * 1000; // Number of milliseconds in a day

  // Calculate the difference in milliseconds and convert it to days
  const diffInDays = Math.floor((currentDate - targetDate) / oneDay);

  return diffInDays;
}

export function getParameterByName(name) {
  name = name.replace(/[\[]/, '\\[').replace(/[\]]/, '\\]');
  const regex = new RegExp(`[\\?&]${name}=([^&#]*)`);
  const results = regex.exec(location.search);
  return results === null ? '' : decodeURIComponent(results[1].replace(/\+/g, ' '));
}

export function generateDisabledFeature(isGUIDverified, hasTokenError) {
  const defaultConfig = [
      'save_chart_properties_to_local_storage',
      'chart_crosshair_menu',
      'order_panel',
      'trading_account_manager',
      'show_object_tree',
      'widget_logo',
  ];

  if (isGUIDverified != 'True' || hasTokenError == 'True') {
      defaultConfig.push('header_saveload');
      return defaultConfig;
  } else {
      return defaultConfig;
  }
}

export function countDecimalPlaces(num) {
  if (Number.isInteger(num)) {
      return 0; // It's an integer, so there are no decimal places.
  } else {
      const decimalPart = num.toString().split('.')[1];
      return decimalPart ? decimalPart.length : 0;
  }
}

export const filterBars = (bars, fromTimestamp, toTimestamp, firstDataRequest = false) => {
  const dataWithinRange = filterDataRange(
    bars,
    firstDataRequest ? new Date(0).getTime() : fromTimestamp,
    toTimestamp
  );

  if (dataWithinRange.length <= 0) {
    const otherBars = bars.filter((x) => x.time < fromTimestamp);
    if (otherBars.length > 0) {
      return {
        bars: [],
        metaInfo: {
          noData: true,
          nextTime: otherBars[otherBars.length - 1].time,
        },
      };
    }
    return { bars: [], metaInfo: { noData: true } };
  }

  return {
    bars: dataWithinRange.filter((x) => x.close !== 0),
    metaInfo: { noData: false },
  };
}

export const getTimelessTimestamp = (timestamp) => {
  const t = formatTimestamp(timestamp);
  const date = new Date(t);
  const timelessDate = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate()));
  return timelessDate.getTime();
}


export function formatUnixTimeWithLuxon(unixTime) {
    // Convert Unix timestamp to Luxon DateTime and set the timezone to GMT+08:00
    var dateTime = luxon.DateTime.fromSeconds(unixTime).setZone('Asia/Shanghai');

    // Format the date to 12-hour format with AM/PM
    var formattedTime = dateTime.toFormat('MM/dd/yyyy hh:mm:ss a');
    return formattedTime;
}



