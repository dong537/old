import type { Access, PayloadRequest } from 'payload'

export const staffRole = (req: PayloadRequest): unknown => req.user?.role
export const isStaff = (req: PayloadRequest): boolean => ['owner', 'publisher', 'editor'].includes(String(staffRole(req)))
export const canPublish = (req: PayloadRequest): boolean => ['owner', 'publisher'].includes(String(staffRole(req)))
export const staff: Access = ({ req }) => isStaff(req)
export const owner: Access = ({ req }) => staffRole(req) === 'owner'
