import { preloadMarketData, fetchSymbolBars, fetchNetForeignBars } from './Loader.js';
import { configurationData, socketUrl, stockSymbolTemplate } from './Config.js';
import { countDecimalPlaces, toTradingViewData } from './Utils.js';

export default () => {
  const socket = new WebSocket(socketUrl);
  let marketData;
  let subscribers = [];
  const subscribedBars = new Map();
  let currentStock
  let currentInterval
  const indices = ["M-O", "PRO", "SVC", "PSEI", "FIN", "HDG", "IND"];
  let indicesBar = []

  socket.onopen = () => {
    console.log('CTW');
  };

  socket.onerror = function (errorEvent) {
    console.error('WebSocket Error:', errorEvent);
  };

  socket.onmessage = (message) => {

    const incomingMessage = JSON.parse(message.data);

    // INDICES UPDATE
    if (incomingMessage.topic?.includes("indices")) {
      
        //UPDATE MARKETDATA INDICES
        const itemToUpdate = marketData.find((item) => item.code === incomingMessage.index);
        if (itemToUpdate) {
            itemToUpdate.lastPrice = incomingMessage.value;
            itemToUpdate.change = incomingMessage.absoluteChange;
            itemToUpdate.changePercentage = incomingMessage.change / 100;
        }

        //UPDATE BARS INDICES
        if(currentInterval == '1D') {
          // console.log('>> Indices', currentInterval, incomingMessage)
          if (incomingMessage.index == currentStock) {
            const currentHighestHigh = Math.max(...indicesBar?.map(item => item.high));
            const currentLowestLow = Math.min(...indicesBar?.map(item => item.low));
  
            indicesBar.push({
              time: incomingMessage.timestamp,
              open:indicesBar[0].open,
              high:Math.max(currentHighestHigh, incomingMessage.value),
              low:Math.min(currentLowestLow, incomingMessage.value),
              close:incomingMessage.value
            })
  
            const lastBar = indicesBar[indicesBar.length - 1];
          
            const barCallback = subscribedBars.get(incomingMessage.index);
            barCallback && barCallback(lastBar);
     
            return
        }
        } else {
          // console.log('>> Indices', currentInterval, incomingMessage)
          if (incomingMessage.index == currentStock) {
            const structuredData = {
              time: incomingMessage.timestamp,
              open:incomingMessage.value,
              high:incomingMessage.value,
              low:incomingMessage.value,
              close:incomingMessage.value
            }        
            const barCallback = subscribedBars.get(incomingMessage.index);
            barCallback && barCallback(structuredData);

            return
        }
        }
    }

    // UPDATE MARKETDATA STOCK
    if (incomingMessage.topic?.includes("/market")) {

        const itemToUpdate = marketData.find((item) => item.code === incomingMessage.stock);
        if (itemToUpdate) {
            itemToUpdate.lastPrice = incomingMessage.qClose;
            itemToUpdate.change = incomingMessage.change;
            itemToUpdate.changePercentage = incomingMessage.changePercentage;
        }
    }
    
    // UPDATE STOCKS BARS
    if(currentInterval == '1D') {
      if (incomingMessage.topic?.includes("/market")) {
        if (incomingMessage.stock == currentStock) {
          const structuredData = {
              time: incomingMessage.timestamp,
              open: incomingMessage.open,
              high: incomingMessage.high,
              low: incomingMessage.low,
              close: incomingMessage.qClose,
          };
          const barCallback = subscribedBars.get(incomingMessage.stock);
          barCallback && barCallback(structuredData);
          return
      }
      }
    } else {
      if (incomingMessage.topic?.includes("/trades")) {

          if (incomingMessage.stock == currentStock) {
              const structuredData = {
                  time: incomingMessage.timestamp,
                  open: incomingMessage.price,
                  high: incomingMessage.price,
                  low: incomingMessage.price,
                  close: incomingMessage.price,
              };
              const barCallback = subscribedBars.get(incomingMessage.stock);
              barCallback && barCallback(structuredData);
              return
          }
      }
    }

  };

  return {
    onReady: async (callback) => {
      marketData = await preloadMarketData();
      if (socket.readyState == WebSocket.OPEN) {
        socket.send(
          JSON.stringify({
              type: 'subscribe',
              topic: `price-updates`,
          })
         );
        socket.send(
          JSON.stringify({
              type: 'subscribe',
              topic: `trades`,
          })
        );
        socket.send(
          JSON.stringify({
              type: 'subscribe',
              topic: `indices`,
          })
        );
      }
      setTimeout(() => callback(configurationData));
    },

    searchSymbols: (userInput, exchange, symbolType, onResultReadyCallback) => {
      // transform data tv format
      const formatOutput = (item) => ({
        symbol: item.code,
        full_name: item.name,
        description: item.name,
        exchange: 'PSE',
        ticker: item.code,
        type: 'stock',
      });

      if (symbolType == 'index') {
        const allIndex = marketData.filter((item) => item.name.includes('INDEX'));
        const output = allIndex.map(formatOutput);
        onResultReadyCallback(output);
      }

      if (userInput === '') {
        const allOutput = marketData.map(formatOutput);
        onResultReadyCallback(allOutput);
        return;
      }

      const output = marketData
        .filter((stock) => stock.code.includes(userInput.toUpperCase()))
        .map(formatOutput);

      onResultReadyCallback(output);
    },

    resolveSymbol: (symbolName, onSymbolResolvedCallback, onResolveErrorCallback, extension) => {
      setTimeout(() => {
        const extractedQuote = marketData.find((item) =>
          item.code === symbolName.replace('#NFF', '')
        );

        let symbolInfo;

        const getPriceScale = (fluctuation) => {
            const decimalPlaces = countDecimalPlaces(fluctuation || 0.02); // 0.02 for indexes
            return 10 ** decimalPlaces;
        };

        const pricescale = getPriceScale(extractedQuote.fluctuation);

        if (symbolName.includes('#NFF')) {
            symbolInfo = {
                ...stockSymbolTemplate,
                id: extractedQuote.id,
                name: symbolName,
                ticker: symbolName,
                description: extractedQuote.name, // ? Missing
                format: 'volume',
                minmov: extractedQuote.fluctuation * 100,
                has_intraday: false,
                intraday_multipliers: ['1'],
                visible_plots_set: 'c', // TODO - Ask
                original_currency_code: extractedQuote.currency,
                currency_code: extractedQuote.currency,
                has_empty_bars: true,
            };
        } else {
            symbolInfo = {
                ...stockSymbolTemplate,
                id: extractedQuote.id,
                name: symbolName,
                ticker: symbolName,
                description: extractedQuote.name, // ? Missing
                minmov: extractedQuote.fluctuation * pricescale,
                pricescale, // ? Missing
                original_currency_code: extractedQuote.currency,
                currency_code: extractedQuote.currency,
            };
        }

        onSymbolResolvedCallback(symbolInfo);
    }, 0)
    },

    getQuotes: (symbols, onDataCallback, onErrorCallback) => {
      const toTradingViewData = (quote) => {
        const symbolQuote = {
          ...stockSymbolTemplate,
          ch: parseFloat(quote?.change),
          chp: quote?.changePercentage * 100,
          description: quote?.name,
          short_name: quote?.code,
          lp: parseFloat(quote?.lastPrice) || quote.currentValue,
          open_price: quote?.openPrice,
          high_price: quote?.high,
          low_price: parseFloat(quote?.low),
          prev_close_price: quote?.previousPrice,
          volume: quote?.volume,
        };

        return {
          s: 'ok',
          n: quote.code,
          v: symbolQuote,
        };
      };

      const filteredData = marketData.filter((item) => symbols.includes(item.code));

      const output = filteredData.map(toTradingViewData);

      onDataCallback(output);
    },

    subscribeQuotes: async (symbols, fastSymbols, onDataCallback, listenerGUID) => {
      // STEP 1: RUN UNSUBSCRIBE ALL FOR CLEANUP

      // STEP 2: SUBSCRIBE WATCHLIST SYMBOLS

      // STEP 3: INITIATE POLLING TO MARKET DATA

  //   if (socket.readyState == WebSocket.OPEN) {

  //     socket.send(
  //         JSON.stringify({
  //             type: 'unsubscribe',
  //             topic: `all`,
  //         })
  //     );

  //     // Subscribe all watchlist items
  //     subscribers = await window.tvWidget
  //         .watchList()
  //         .then((res) => res.getList(res.getActiveListId()));

  //     if (subscribers.length > 0) {
  //         subscribers.forEach((symbol) => {
  //             socket.send(
  //                 JSON.stringify({
  //                     type: 'subscribe',
  //                     topic: `stocks/${symbol}/market`,
  //                 })
  //             );
  //         });
  //     }

  //     // Subscribe stock coming from search
  //     const currentSymbol = symbols[0]
  //     socket.send(
  //         JSON.stringify({
  //             type: 'subscribe',
  //             topic: `stocks/${currentSymbol}/market`,
  //         })
  //     ); 
  // }

      setInterval(() => {
        const filteredData = marketData.filter((item) => symbols.includes(item.code));
        const output = filteredData.map(toTradingViewData);
        onDataCallback(output);
      }, 1000);
    },

    unsubscribeQuotes: (listenerGUID) => {},

    getBars: async (symbolInfo, resolution, periodParams, onHistoryCallback, onErrorCallback) => {
      currentStock = symbolInfo.name.replace("#NFF", "")
      currentInterval = resolution

      try {
        if (symbolInfo.name.includes('#NFF')) {
          const { bars, metaInfo } = await fetchNetForeignBars(symbolInfo.id, periodParams);

          if (bars.length < 1) {
            onHistoryCallback([], { noData: true });
          } else {
            onHistoryCallback(bars, metaInfo);
          }
          return;
        }

        const { bars, metaInfo } = await fetchSymbolBars(symbolInfo.id, resolution, periodParams);

        if (bars.length < 1) {
          onHistoryCallback([], { noData: true });
        } else {
          // store indices last bar
          if(indices.includes(currentStock)) {
            indicesBar = [bars[bars.length - 1]]
          }
     
          onHistoryCallback(bars, metaInfo);
        }
      } catch (error) {
        onErrorCallback(error.message);
      }
    },

    subscribeBars: (
      symbolInfo,
      resolution,
      onRealtimeCallback,
      subscriberUID,
      onResetCacheNeededCallback
    ) => {
      if (symbolInfo.name.includes('#NFF')) {
        return;
      }
      subscribedBars.set(symbolInfo.name, onRealtimeCallback);
    },

    unsubscribeBars: (subscriberUID) => {},
  };
};
