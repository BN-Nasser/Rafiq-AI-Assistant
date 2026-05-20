import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np


CHART_COLORS = ["#2E75B6", "#00B0F0", "#1F3864", "#00B050", "#FFC000", "#C00000"]


class ChartTool:
    def _setup_style(self, fig, ax, title: str):
        ax.set_title(title, fontsize=13, fontweight="bold", color="#1F3864", pad=15)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", alpha=0.3, linestyle="--")
        fig.patch.set_facecolor("white")

    def bar_chart(self, data: dict, title: str, output_path: str) -> str:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        bars = ax.bar(
            data.keys(),
            data.values(),
            color=CHART_COLORS[: len(data)],
            edgecolor="white",
            linewidth=0.5,
            width=0.6,
        )
        for bar in bars:
            h = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                h + 0.3,
                str(int(h)),
                ha="center",
                va="bottom",
                fontsize=10,
                color="#1F3864",
                fontweight="bold",
            )
        self._setup_style(fig, ax, title)
        ax.set_facecolor("#F2F7FF")
        plt.tight_layout()
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        plt.savefig(output_path, dpi=150, bbox_inches="tight")
        plt.close()
        return output_path

    def pie_chart(self, data: dict, title: str, output_path: str) -> str:
        fig, ax = plt.subplots(figsize=(7, 5))
        wedges, texts, autotexts = ax.pie(
            data.values(),
            labels=data.keys(),
            colors=CHART_COLORS[: len(data)],
            autopct="%1.1f%%",
            startangle=90,
            pctdistance=0.85,
            wedgeprops={"linewidth": 2, "edgecolor": "white"},
        )
        for text in autotexts:
            text.set_fontsize(10)
            text.set_fontweight("bold")
            text.set_color("white")
        ax.set_title(title, fontsize=13, fontweight="bold", color="#1F3864", pad=15)
        plt.tight_layout()
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        plt.savefig(output_path, dpi=150, bbox_inches="tight")
        plt.close()
        return output_path

    def line_chart(self, data: dict, title: str, output_path: str) -> str:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        for i, (label, values) in enumerate(data.items()):
            color = CHART_COLORS[i % len(CHART_COLORS)]
            ax.plot(values, label=label, color=color, linewidth=2.5, marker="o", markersize=5)
        ax.legend(framealpha=0.9)
        self._setup_style(fig, ax, title)
        ax.set_facecolor("#F2F7FF")
        plt.tight_layout()
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        plt.savefig(output_path, dpi=150, bbox_inches="tight")
        plt.close()
        return output_path