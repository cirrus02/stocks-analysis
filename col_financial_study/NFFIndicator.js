/* eslint-disable object-shorthand */
/* eslint-disable no-underscore-dangle */
/* eslint-disable no-unused-vars */
/* eslint-disable class-methods-use-this */

// TODO - Refactor

import { baseUrl } from './Config.js';

export default class NFFIndicator {
  constructor() {
    this.host = baseUrl; // TODO
  }

  create(PineJS) {
    return {
      name: 'Net Foreign Flow',
      metainfo: {
        _metainfoVersion: 51,

        id: 'NFF@tv-basicstudies-1',
        name: 'Net Foreign Flow',
        description: 'Net Foreign Flow',
        shortDescription: 'Net Foreign Flow',

        isCustomIndicator: true,
        is_hidden_study: false,
        is_price_study: false,
        // isTVScript: false,
        // isTVScriptStub: false,

        format: {
          type: 'volume',
          // precision: 0,
        },

        plots: [
          { id: 'plot_0', type: 'line' },
          {
            id: 'plot_1',
            type: 'colorer',
            target: 'plot_0',
            palette: 'palette_0',
          },
        ],

        styles: {
          plot_0: {
            // Output name will be displayed in the Style window
            title: 'Net Foreign Flow',
            histogramBase: 0,
          },
        },

        palettes: {
          palette_0: {
            colors: {
              0: {
                name: 'Positive', // TODO
              },
              1: {
                name: 'Negative', // TODO
              },
            },
          },
        },

        defaults: {
          styles: {
            plot_0: {
              linestyle: 0,
              visible: true,
              linewidth: 2,
              plottype: 5,
            },
          },

          palettes: {
            palette_0: {
              colors: {
                0: {
                  // color: '#26a69a',
                  color: 'rgba(38, 166, 154, 1)',
                  width: 1,
                  style: 1,
                },
                1: {
                  // color: '#ef5350',
                  color: 'rgba(239, 83, 80, 1)',
                  width: 1,
                  style: 1,
                },
              },
            },
          },

          precision: 0,
          inputs: {},
        },

        inputs: [],
      },
      // Note: Do not remove explicit function declaration. This will break the indicator
      constructor: function () {
        this.init = function (context, inputCallback) {
          this._context = context;
          this._input = inputCallback;

          this._context.select_sym(0);
          const symbol = `${this._context.symbol.info.name}#NFF`;
          this._context.new_sym(symbol, PineJS.Std.period(this._context));
        };

        this.main = function (context, inputCallback) {
          this._context = context;
          this._input = inputCallback;

          this._context.select_sym(1);

          const v = parseInt(PineJS.Std.close(this._context));

          const colorIndex = v > 0 ? 0 : 1;

          return [v, colorIndex];
        };
      },
    };
  }
}
