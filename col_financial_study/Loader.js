import { baseUrl, contextValue } from './Config.js'
import { formatTimestamp, filterDataRange, filterBars, getTimelessTimestamp } from './Utils.js';


export const preloadMarketData = async () => {
    const limit = 500;
    const offset = 0;

    const quotesResponse = await fetch(`${baseUrl}/quotes?limit=${limit}&offset=${offset}`, {
        credentials: 'include',
        headers: {
            'col-app-key': contextValue,
        },
    });

    const quotesData = await quotesResponse.json()

    const indicesResponse = await fetch(`${baseUrl}/indices`, {
        credentials: 'include',
        headers: {
            'col-app-key': contextValue,
        },
    });

    const indiceData = await indicesResponse.json()

    const modifiedIndiceData = indiceData.map(indice => ({
        ...indice,
        fluctuation: 1
    }));

    const combinedData = [...quotesData, ...modifiedIndiceData];

    return combinedData
}

export const fetchSymbolBars = async (symbolId, resolution, periodParams) => {
    const { from, to, countBack: countback, firstDataRequest } = periodParams;

    const toTimestamp = formatTimestamp(to);
    const fromTimestamp = formatTimestamp(from);

    let fromParameter = fromTimestamp - 86400000 * 7; // TODO - Magic Number

    if (resolution !== '1D') {
        fromParameter = fromTimestamp - 86400000 * 3; // TODO - Magic Number
    }

    const urlParams = new URLSearchParams({
        resolution,
        from: firstDataRequest ? new Date(0).getTime() : fromParameter,
        to: firstDataRequest ? new Date().getTime() : toTimestamp,
        countback
    });


    try {
        const response = await fetch(`${baseUrl}/quotes/${symbolId}/chart?${urlParams}`, {
            credentials: 'include',
            headers: {
                'col-app-key': contextValue,
            },
        });

        const result = await response.json();


        const bars = result.map((row) => {
            const output = {
                ...row,
                time: parseInt(row.timestamp) * 1000,
            };
            if (resolution === '1D') {
                output.time = getTimelessTimestamp(parseInt(row.timestamp));
            } else {
                output.time = parseInt(row.timestamp) * 1000;
            }

            return {
                ...output,
                open: parseFloat(output.open),
                high: parseFloat(output.high),
                low: parseFloat(output.low),
                close: parseFloat(output.close),
            };
        });

        return filterBars(bars, fromTimestamp, toTimestamp, firstDataRequest);

    } catch (error) {
        console.log('Error in fetchSymbolBars', error)
    }

}

export const fetchNetForeignBars = async (symbolId, periodParams) => {
    const { from, to, countBack, firstDataRequest } = periodParams;

    const toTimestamp = formatTimestamp(to);
    const fromTimestamp = formatTimestamp(from);

    try {
        const response = await fetch(`${baseUrl}/quotes/${symbolId}/net-foreign-flow`, {
            credentials: 'include',
            headers: {
                'col-app-key': contextValue,
            },
        });

        const result = await response.json();

        let bars = result.map((row) => {
            const output = {
                close: parseFloat(row.NFS),
                open: parseFloat(row.NFS),
                high: parseFloat(row.NFS),
                low: parseFloat(row.NFS),
                time: parseInt(row.timestamp) * 1000,
                date: new Date(parseInt(row.timestamp) * 1000),
            };
            output.time = getTimelessTimestamp(parseInt(row.timestamp));
            return output;
        });

        return filterBars(bars, fromTimestamp, toTimestamp, firstDataRequest);
    } catch (error) {
        console.log('error in fetch net foreign bars', error)
    }
}

