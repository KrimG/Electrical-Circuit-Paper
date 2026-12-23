# SolarStorm GIC Simulator

Stage 1 (Python reference model) is verified. Stage 2 (MATLAB, R2026b) is implemented and awaiting its first run.

    pip install -r requirements.txt
    python -m validation.verify_stage1            # 23 checks
    python -m validation.run_stage1_scenarios     # -> results/python/
    # MATLAB:  cd matlab; verify_matlab; main_simulation   -> results/matlab/
    python -m validation.compare_environments --test results/matlab --label MATLAB

Documentation:
- documentation/mathematical_model.md
- documentation/matlab_guide.md
