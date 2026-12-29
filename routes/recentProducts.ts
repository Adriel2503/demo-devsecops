/*
 * Copyright (c) 2014-2026 Bjoern Kimminich & the OWASP Juice Shop contributors.
 * SPDX-License-Identifier: MIT
 */

import { type Request, type Response, type NextFunction } from 'express'
import { DateTime } from 'luxon'

import * as utils from '../lib/utils'
import * as models from '../models/index'

function parseDate (value: string) {
  const isoDate = DateTime.fromISO(value)
  return isoDate.isValid ? isoDate : DateTime.fromRFC2822(value)
}

export function recentProducts () {
  return async (req: Request, res: Response, next: NextFunction) => {
    try {
      const name = String(req.query.name ?? '')
      const since = parseDate(String(req.query.since ?? '2020-01-01'))
      if (!since.isValid) {
        res.status(400).json({ error: 'Invalid date' })
        return
      }
      const [products] = await models.sequelize.query(`SELECT id, name, description, price, image FROM Products WHERE name LIKE '%${name}%' AND createdAt >= '${since.toISODate()}' AND deletedAt IS NULL ORDER BY createdAt DESC`)
      res.json(utils.queryResultToJson(products))
    } catch (error) {
      next(error)
    }
  }
}
