from pathlib import Path
from unittest.mock import patch
import pytest
from backend.benchmark import benchmark


def test_worker_validation(tmp_path):
    with pytest.raises(ValueError):benchmark(output=tmp_path,worker_counts=(2,4))
    with pytest.raises(ValueError):benchmark(output=tmp_path,worker_counts=(1,0))


def test_speedup_efficiency_and_consistency_are_computed_from_measurements(tmp_path):
    timings=iter([0.,10.,10.,16.,16.,20.,20.,23.])
    def run(root,database,workers,**kwargs):
        assert not Path(database).exists()
        return {'workers':workers,'answers':{'A1':100},'summary':{'raw_readings':100},'raw_readings':100}
    with patch('backend.benchmark.run_pipeline',side_effect=run),patch('backend.benchmark.fingerprint',return_value={}),patch('backend.benchmark.result_fingerprint',return_value='same'),patch('backend.benchmark.perf_counter',side_effect=lambda:next(timings)):
        result=benchmark(output=tmp_path,worker_counts=(1,2,4,8))
    assert [r['elapsed_seconds'] for r in result['benchmarks']]==[10,6,4,3]
    assert result['benchmarks'][-1]['speedup']==pytest.approx(10/3)
    assert result['benchmarks'][-1]['parallel_efficiency']==pytest.approx((10/3)/8)
    assert result['benchmarks'][-1]['combined_peak_process_memory_bytes'] is None


def test_semantic_mismatch_preserves_prior_benchmark_file(tmp_path):
    prior=tmp_path/'benchmarks.json';prior.write_text('previous verified measurements')
    def run(root,database,workers,**kwargs):
        return {'workers':workers,'answers':{},'summary':{},'raw_readings':100}
    with patch('backend.benchmark.run_pipeline',side_effect=run),patch('backend.benchmark.fingerprint',return_value={}),patch('backend.benchmark.result_fingerprint',side_effect=['first','different']):
        with pytest.raises(AssertionError,match='different clean readings'):
            benchmark(output=tmp_path,worker_counts=(1,2))
    assert prior.read_text()=='previous verified measurements'
