"""
Train the early-warning model and print an honest evaluation.

    python -m app.generate_data   # once, to create the dataset
    python -m app.train_model
"""

from .model import train_and_save_model


def _row(name: str, scores: dict) -> str:
    return (f"  {name:<22} precision {scores['precision']:.2f}   "
            f"recall {scores['recall']:.2f}")


def main():
    _, m = train_and_save_model()

    print(f"\nChosen model: {m['chosen_model']}")
    print(f"Test set: {m['test_rows']:,} stop events, "
          f"{m['bunching_ahead_rate']:.0%} bunched {m['horizon_stops']} stops later\n")
    print("Predicting bunching", m["horizon_stops"], "stops ahead:")
    print(_row("Model", m["model"]))
    print(_row("Persistence baseline", m["persistence_baseline"]))
    print(f"  Model ROC-AUC {m['model']['roc_auc']:.2f}   PR-AUC {m['model']['pr_auc']:.2f}\n")
    print("Early warnings (bus looks fine now, bunched later):")
    print(f"  {m['new_bunching_events']:,} such events in the test days")
    print(f"  Model caught {m['new_bunching_caught_by_model']:,} "
          f"({m['new_bunching_recall']:.0%}); the baseline catches none by definition")
    print(f"  Early alerts raised: {m['early_alerts_raised']:,}, "
          f"of which {m['early_alert_precision']:.0%} were followed by bunching")


if __name__ == "__main__":
    main()
