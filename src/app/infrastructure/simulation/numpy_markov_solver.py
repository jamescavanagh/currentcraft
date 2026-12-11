"""Actual NumPy implementation of the array-free MarkovSolverPort."""
import numpy as np
from app.domain.contract.markov_path import MarkovValidationError
from app.application.simulation.markov_evaluator import system,projection,check_deadline


class NumpyMarkovSolver:
    def solve(self,chain,clause_id,horizon=12,deadline=None):
        if type(horizon) is not int or not 1<=horizon<=120:raise MarkovValidationError('invalid horizon')
        check_deadline(deadline)
        q,r,start=system(chain)
        Q=np.array(q,dtype=np.float64);R=np.array(r,dtype=np.float64)
        try:
            radius=float(np.max(np.abs(np.linalg.eigvals(Q))))
            a=np.eye(len(q))-Q
            cond=float(np.linalg.cond(a))
        except np.linalg.LinAlgError:
            raise MarkovValidationError('transient system diagnostic failed') from None
        if not np.isfinite(radius) or radius>=1-1e-12 or not np.isfinite(cond) or cond>1e12:
            raise MarkovValidationError('nonabsorbing or ill-conditioned transient system')
        rhs=np.column_stack((R,np.ones(len(q))))
        try:result=np.linalg.solve(a,rhs)
        except np.linalg.LinAlgError:raise MarkovValidationError('singular transient system') from None
        check_deadline(deadline)
        residual=float(np.max(np.abs(a@result-rhs)))
        if not np.isfinite(result).all() or residual>1e-9 or np.any(result[:,:2]<-1e-9) or np.any(result[:,:2]>1+1e-9) or np.any(result[:,2]<0):
            raise MarkovValidationError('invalid solve result')
        return projection(chain,clause_id,horizon,q,r,start,result.tolist(),residual,'numpy-solve',deadline)
