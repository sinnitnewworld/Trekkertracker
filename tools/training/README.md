# Training the aerial person model (D81)

The station's person model (D-FINE) learned from ordinary photos: people seen from the side, at eye level. From a
drone at 40–60 m a person is a few pixels of head and shoulders, often half hidden. This kit teaches the same model
what people look like **from above**, using a public aerial dataset plus the people your own operators confirmed or
marked on the replay.

Nothing here changes the station by itself. The result is a file, `model.onnx`. You add it to the station, compare it
with the current model on your own footage, and switch only if it is better.

**What has been tested, honestly:** the whole chain ran here on a computer without a graphics card, on made-up
pictures (red rectangles standing in for people). It prepared a set, trained for two passes, exported the file,
checked the file gives the same answers as the trained model **in the station's own runtime**, added it to a
station with `tt-admin model add`, and scored it with `tt-admin model compare`. A real training run on HERIDAL with a
graphics card has **not** been done yet, so how much better it gets is unknown.

## What you need

- A computer with an NVIDIA graphics card and 16–24 GB of graphics memory, running Linux. Renting one by the hour
  works (any cloud GPU provider). Expect hours, not days; the first pass over the data prints how many minutes each
  pass takes, so you can work out the total.
- About 30 GB of disk.
- Python 3.12 or 3.13.

## Step 1. Export your own labels from the station

On the station:

    tt-admin labels export --out /tmp/our-labels

This holds every person an operator confirmed on the Review screen, plus every person they **boxed on a replay**
because the AI missed them. Those missed people are the most useful examples there are. Copy the folder to the
training computer. It contains frames from your site: treat it like any other site footage (keep it private, delete
it from the rented computer when done).

## Step 2. Get HERIDAL and check its licence

HERIDAL is a set of large drone photos (4000×3000) of people in rough terrain, made by the University of Split for
search and rescue research. It is listed as CC BY 3.0: commercial use allowed **with credit**. We read that from
the AIR project's notes; the dataset's own page could not be reached from our build machine, so **open the dataset
page yourself and confirm the licence before using it.** If it is not CC BY (or another licence that allows
commercial use), stop and use only your own labels.

Download it and unpack it so the photos and their `.xml` box files are in one folder, for example `~/heridal`. The
kit reads any dataset in this "Pascal VOC" layout (`.xml` beside the photo, or in a `labels` or `Annotations`
folder next to them).

Do not use VisDrone (no licence given), or WiSARD, SARD or NOMAD until their licences are confirmed in writing.

## Step 3. Set up the training computer

    git clone <this repository> && cd Trekkertracker/tools/training
    python3 -m venv ~/tt-train && . ~/tt-train/bin/activate
    pip install -r requirements.txt

`torch` from PyPI includes the graphics card support. Check it sees the card:

    python -c "import torch; print(torch.cuda.is_available())"     # must print True

If it prints False, the card's driver is too old for this torch: install the torch build that matches the driver
(see pytorch.org), keeping the same version number.

## Step 4. Make the training set

    python prepare.py --voc ~/heridal --station ~/our-labels --out ~/dataset

It cuts every photo into 640×640 squares (the size the station looks at), keeps the squares with people in them
and a quarter of the empty ones (from HERIDAL only: your own frames are only partly labelled, so their empty squares
might hide an unlabelled person), and holds back whole flights for checking. It prints how many squares and people
went into each part, for example (made-up numbers):

    {"train": {"tiles": 5210, "people": 7432}, "val": {"tiles": 901, "people": 1311}}

Your own frames are held back by **day**, so a flight is never in both parts. If you have very few of your own
labels yet, train on HERIDAL alone and add your labels later.

## Step 5. Check the setup in two minutes

    python train.py --data ~/dataset --out ~/run-check --smoke

This downloads the starting model (`ustc-community/dfine-small-obj2coco`, Apache-2.0, the same one the station runs),
runs two training steps and exports the file. It must end with a line containing `"export_check"`. If it ends with
"does not match the trained one", stop: the versions are not the ones in `requirements.txt`.

## Step 6. Train

    python train.py --data ~/dataset --out ~/run1 --epochs 40 --batch 8

Before training it scores the starting model on the held-back squares, then prints one line per pass, for example (made-up numbers):

    {"before": {"people": 1311, "found": 412, "recall": 0.314, "false_boxes": 96, "tiles": 901}}
    {"epoch": 1, "loss": 14.2, "val": {"people": 1311, "found": 655, "recall": 0.5, "false_boxes": 140, ...}, "minutes": 6.1}

`found` is how many held-back people it found at the station's own "sure enough" level; `false_boxes` is how many
boxes it drew on nothing. It keeps the best pass (most people found; fewer false boxes breaks a tie) and exports that
one as `~/run1/model.onnx`. Everything is also written to `~/run1/report.json`.

If graphics memory runs out, use `--batch 4`. For the bigger, slower model, add
`--base ustc-community/dfine-medium-obj2coco`.

The export is checked automatically: the file must give the same answers as the trained model in onnxruntime 1.22.1,
the version the station uses. A file that fails this check is not written as usable.

## Step 7. Add it to the station and compare

Copy `model.onnx` to the station, then:

    tt-admin model add dfine-s-aerial --file model.onnx \
        --source "fine-tuned from dfine-s on HERIDAL (Univ. of Split, CC BY 3.0) and our marks, <date>"

The source line is the credit HERIDAL's licence asks for: keep it. This copies the file in and checks it loads and
has the right outputs. It does **not** switch anything on.

Then compare it with the current model on your own labelled footage:

    tt-admin labels export --out /tmp/check-labels
    tt-admin model compare --labels /tmp/check-labels --candidate dfine-s-aerial

It prints how many confirmed people each model finds, how many rejected boxes it still calls a person, and how many
of the people **the AI had missed** it now finds. **Only frames the new model never trained on count**: export the
check labels from days after the training export, or the result will look better than it is.

## Step 8. Switch, or not

Switch only if the new model finds more people **and** is not fooled more often. To switch, set
`TT_DETECTOR=dfine-s-aerial` in the station's settings and restart it. To go back, set it to `dfine-s` again. Both
stay installed.

Keep `report.json` and the compare output together with the model: they are the record of why it was switched on.
