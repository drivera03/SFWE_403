import { api } from './api';

// Laboratory information (ConOps 6.1.1). Anyone can read it; lab managers edit it.
export const getLabInfo = async () => (await api.get('/lab-info')).data;

export const updateLabInfo = async (info) => (await api.put('/lab-info', info)).data;
