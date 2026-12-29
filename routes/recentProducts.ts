/*
 * Copyright (c) 2014-2026 Bjoern Kimminich & the OWASP Juice Shop contributors.
 * SPDX-License-Identifier: MIT
 */

import { type Request, type Response, type NextFunction } from 'express'
import { QueryTypes } from 'sequelize'

import * as utils from '../lib/utils'
import * as models from '../models/index'

const MAX_NAME_LENGTH = 100
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/

export function recentProducts () {
  return async (req: Request, res: Response, next: NextFunction) => {
    try {
      const { name = '', since = '2020-01-01' } = req.query
      if (typeof name !== 'string' || name.length > MAX_NAME_LENGTH) {
        res.status(400).json({ error: 'Invalid name' })
        return
      }
      if (typeof since !== 'string' || !ISO_DATE.test(since) || Number.isNaN(Date.parse(since))) {
        res.status(400).json({ error: 'Invalid date' })
        return
      }
      const products = await models.sequelize.query(
        'SELECT id, name, description, price, image FROM Products WHERE instr(lower(name), lower(:name)) > 0 AND createdAt >= :since AND deletedAt IS NULL ORDER BY createdAt DESC LIMIT 50',
        { replacements: { name, since }, type: QueryTypes.SELECT }
      )
      res.json(utils.queryResultToJson(products))
    } catch (error) {
      next(error)
    }
  }
}
