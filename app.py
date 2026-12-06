import multiprocessing

from bpm_analyzer.gui import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
