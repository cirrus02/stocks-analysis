"""stocks_cuda package."""

from .colfinancial import ColFinancialClient
from .service import ColFinancialStockAnalysisService, StockAnalysisService

__all__ = [
	"analysis",
	"data",
	"gpu",
	"cli",
	"service",
	"colfinancial",
	"StockAnalysisService",
	"ColFinancialStockAnalysisService",
	"ColFinancialClient",
	"IndexBatchAnalyzer",
]


def __getattr__(name: str):
	if name == "IndexBatchAnalyzer":
		from .index_batch import IndexBatchAnalyzer

		return IndexBatchAnalyzer
	raise AttributeError(f"module 'stocks_cuda' has no attribute {name!r}")
